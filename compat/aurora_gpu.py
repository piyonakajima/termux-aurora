"""Measure a fixed FP32 matrix kernel in a private headless OpenGL ES context.

Run in a fresh Termux process, outside PRoot. No Android window or X server
is needed. The rate includes submission and synchronization. It is specific
to this kernel, not a theoretical peak or an estimate of model throughput.
"""
from array import array
from contextlib import contextmanager
import ctypes as C
import os
import random
import re
import sys
from time import perf_counter
from types import SimpleNamespace


class GPUError(RuntimeError):
    """GPU unavailable, a driver error, or a failed result check."""


_SIZE = 512
# Each group of 8x8 threads writes a 32x32 tile. Matrices A (column-major)
# and B (row-major) use vec4 for contiguous reads. Rotate groups of four
# input rows between dispatches so a stale output cannot pass validation.
_SHADER = b"""#version 310 es
precision highp float;
precision highp int;
layout(local_size_x=8, local_size_y=8) in;
layout(std430, binding=0) readonly buffer MatrixA { vec4 a[]; };
layout(std430, binding=1) readonly buffer MatrixB { vec4 b[]; };
layout(std430, binding=2) writeonly buffer MatrixC { vec4 c[]; };
uniform uint shiftRows;
shared vec4 tileA[8][8];
shared vec4 tileB[8][8];

void main() {
    uint stride = gl_NumWorkGroups.x * 8u;
    uint x = gl_LocalInvocationID.x;
    uint y = gl_LocalInvocationID.y;
    uint col = gl_GlobalInvocationID.x;
    uint src = (gl_WorkGroupID.y * 8u + x + shiftRows) % stride;
    uint dst = gl_GlobalInvocationID.y * 4u * stride + col;
    vec4 r0 = vec4(0), r1 = vec4(0), r2 = vec4(0), r3 = vec4(0);
    for (uint base = 0u; base < stride * 4u; base += 8u) {
        uint k = (base + y) * stride;
        tileA[y][x] = a[k + src];
        tileB[y][x] = b[k + col];
        barrier();
        for (int i = 0; i < 8; ++i) {
            vec4 aa = tileA[i][y];
            vec4 bb = tileB[i][x];
            r0 += aa.x * bb;
            r1 += aa.y * bb;
            r2 += aa.z * bb;
            r3 += aa.w * bb;
        }
        barrier();
    }
    c[dst] = r0;
    c[dst + stride] = r1;
    c[dst + 2u * stride] = r2;
    c[dst + 3u * stride] = r3;
}
"""

_PTR, _INT, _UINT, _STR = C.c_void_p, C.c_int, C.c_uint, C.c_char_p
_SIZEPTR = C.c_ssize_t
_SSBO = 0x90D2  # GL_SHADER_STORAGE_BUFFER


def _load(*names):
    # A Termux package can install a second EGL loader. On Android never
    # select a library from PATH, LD_LIBRARY_PATH or the current directory.
    libdir = "/system/lib64/" if C.sizeof(_PTR) == 8 else "/system/lib/"
    if hasattr(sys, "getandroidapilevel") or os.path.isdir(libdir):
        names = [libdir + name for name in names if name.endswith(".so")]
    for name in names:
        try:
            return C.CDLL(name)
        except OSError:
            continue
    raise GPUError(f"{names[0]} を読み込めません。Android の Termux で実行してください。")


def _bind(lib, name, result, *params, lookup=None):
    try:
        fn = getattr(lib, name)
    except AttributeError:
        address = lookup(name.encode()) if lookup else None
        if not address:
            raise GPUError(f"ドライバーに {name} がありません。")
        return C.CFUNCTYPE(result, *params)(address)
    fn.restype = result
    fn.argtypes = params
    return fn


def _egl_api():
    lib = _load("libEGL.so", "libEGL.so.1")

    def bind(name, result, *params):
        return _bind(lib, "egl" + name, result, *params)

    return SimpleNamespace(
        error=bind("GetError", _INT),
        display=bind("GetDisplay", _PTR, _PTR),
        initialize=bind("Initialize", _UINT, _PTR, _PTR, _PTR),
        bind_api=bind("BindAPI", _UINT, _UINT),
        choose=bind("ChooseConfig", _UINT, _PTR, _PTR, _PTR, _INT, _PTR),
        create=bind("CreateContext", _PTR, _PTR, _PTR, _PTR, _PTR),
        surface=bind("CreatePbufferSurface", _PTR, _PTR, _PTR, _PTR),
        current=bind("MakeCurrent", _UINT, _PTR, _PTR, _PTR, _PTR),
        destroy=bind("DestroyContext", _UINT, _PTR, _PTR),
        release=bind("DestroySurface", _UINT, _PTR, _PTR),
        terminate=bind("Terminate", _UINT, _PTR),
        lookup=bind("GetProcAddress", _PTR, _STR),
    )


@contextmanager
def _context():
    egl = _egl_api()

    def require(handle, label):
        if not handle:
            raise GPUError(f"{label} に失敗しました（EGL 0x{egl.error():04x}）。")
        return handle

    display = require(egl.display(None), "eglGetDisplay")
    require(egl.initialize(display, None, None), "eglInitialize")
    context = surface = None
    try:
        require(egl.bind_api(0x30A0), "eglBindAPI")  # EGL_OPENGL_ES_API
        # EGL_SURFACE_TYPE=PBUFFER_BIT, EGL_RENDERABLE_TYPE=OPENGL_ES3_BIT.
        attrs = (_INT * 5)(0x3033, 1, 0x3040, 0x40, 0x3038)
        config, count = _PTR(), _INT()
        require(egl.choose(display, attrs, C.byref(config), 1, C.byref(count)), "eglChooseConfig")
        if count.value != 1:
            raise GPUError("画面なしで使える OpenGL ES 3 の設定がありません。")
        version = (_INT * 3)(0x3098, 3, 0x3038)  # EGL_CONTEXT_CLIENT_VERSION
        context = require(egl.create(display, config, None, version), "eglCreateContext")
        pixel = (_INT * 5)(0x3057, 1, 0x3056, 1, 0x3038)  # width and height
        surface = require(egl.surface(display, config, pixel), "eglCreatePbufferSurface")
        require(egl.current(display, surface, surface, context), "eglMakeCurrent")
        lib = _load("libGLESv3.so", "libGLESv2.so", "libGLESv2.so.2")

        def bind(name, result, *params):
            return _bind(lib, "gl" + name, result, *params, lookup=egl.lookup)

        yield bind
    finally:
        # No sharing. Destroying the private context also frees its GL objects.
        if context:
            egl.current(display, None, None, None)
            egl.destroy(display, context)
        if surface:
            egl.release(display, surface)
        egl.terminate(display)


def _check(error, stage):
    code = error()
    if code:
        raise GPUError(f"{stage} で OpenGL ES エラー 0x{code:04x} が発生しました。")


def _info(bind):
    string = bind("GetString", _STR, _UINT)
    values = {key: (string(enum) or b"").decode("utf-8", "replace").strip()
              for key, enum in (("vendor", 0x1F00), ("gpu", 0x1F01), ("gl", 0x1F02))}
    _check(bind("GetError", _UINT), "GPU の確認")
    if not all(values.values()):
        raise GPUError("GPU の機種名と OpenGL ES のバージョンを確認できません。")
    match = re.search(r"OpenGL ES (\d+)\.(\d+)", values["gl"])
    if not match or tuple(map(int, match.groups())) < (3, 1):
        raise GPUError(f"OpenGL ES 3.1 以上が必要です（{values['gl']}）。")
    return values


def _hardware(info):
    renderer = " ".join(info.values()).lower()
    names = ("swiftshader", "llvmpipe", "softpipe", "swrast", "lavapipe", "software",
             "microsoft basic render", "gdi generic", "gles emulator")
    if any(name in renderer for name in names) or re.search(r"\b(?:cpu|warp)\b", renderer):
        raise GPUError(f"ソフトウェア描画のため GPU 性能は測定できません（{info['gpu']}）。")
    return info


def probe():
    """Identify the current device. This does not claim the shader has run."""
    with _context() as bind:
        return _hardware(_info(bind))


def _program(bind, error):
    shader = bind("CreateShader", _UINT, _UINT)(0x91B9)  # GL_COMPUTE_SHADER
    source = _STR(_SHADER)
    bind("ShaderSource", None, _UINT, _INT, _PTR, _PTR)(shader, 1, C.byref(source), None)
    bind("CompileShader", None, _UINT)(shader)

    def check_status(kind, handle, enum):
        ok = _INT()
        bind("Get" + kind + "iv", None, _UINT, _UINT, _PTR)(handle, enum, C.byref(ok))
        _check(error, kind)
        if not ok.value:
            log = C.create_string_buffer(512)
            bind("Get" + kind + "InfoLog", None, _UINT, _INT, _PTR, _PTR)(
                handle, len(log), None, log)
            raise GPUError(f"{kind} の作成に失敗しました。{log.value.decode('utf-8', 'replace')}")

    check_status("Shader", shader, 0x8B81)  # GL_COMPILE_STATUS
    program = bind("CreateProgram", _UINT)()
    bind("AttachShader", None, _UINT, _UINT)(program, shader)
    bind("LinkProgram", None, _UINT)(program)
    check_status("Program", program, 0x8B82)  # GL_LINK_STATUS
    bind("UseProgram", None, _UINT)(program)
    location = bind("GetUniformLocation", _INT, _UINT, _STR)(program, b"shiftRows")
    _check(error, "シェーダーの初期化")
    if location < 0:
        raise GPUError("行列のオフセットを設定できません。")
    return location


def _inputs(n):
    # Exact FP32 sums. Even the largest possible partial sum at n=512
    # is <= 2**23. No tolerance is needed for fused vs separate multiply-add.
    rng = random.Random(0xA310)
    return tuple(array("f", (x - 128 for x in rng.randbytes(n * n))) for _ in range(2))


def _verify(a, b, result, n):
    """Check independent CPU dot products distributed over the entire matrix."""
    rng = random.Random(0xB310)
    corners = (0, 1, 3, 4, 31, n - 1)
    points = [(i, j) for i in corners for j in corners]
    points += [(rng.randrange(n), rng.randrange(n)) for _ in range(128)]
    for i, j in points:
        expected = sum(a[k + i] * b[k + j] for k in range(0, n * n, n))
        if result[i * n + j] != expected:
            raise GPUError(f"GPU の計算が CPU の検算と一致しません（行 {i}、列 {j}）。")


class _Gemm:
    def __init__(self, bind, n):
        self.n = n
        self.error = bind("GetError", _UINT)
        self.location = _program(bind, self.error)
        self.shift = bind("Uniform1ui", None, _INT, _UINT)
        self.dispatch = bind("DispatchCompute", None, _UINT, _UINT, _UINT)
        self.barrier = bind("MemoryBarrier", None, _UINT)
        self.finish = bind("Finish", None)
        self.map = bind("MapBufferRange", _PTR, _UINT, _SIZEPTR, _SIZEPTR, _UINT)
        self.unmap = bind("UnmapBuffer", C.c_ubyte, _UINT)

        a, b = _inputs(n)
        self.length = n * n * a.itemsize
        names = (_UINT * 3)()
        bind("GenBuffers", None, _INT, _PTR)(len(names), names)
        for index, data in enumerate((a, b, None)):
            bind("BindBuffer", None, _UINT, _UINT)(_SSBO, names[index])
            address = data.buffer_info()[0] if data is not None else None
            bind("BufferData", None, _UINT, _SIZEPTR, _PTR, _UINT)(
                _SSBO, self.length, address, 0x88E4 if data is not None else 0x88E9)
            bind("BindBufferBase", None, _UINT, _UINT, _UINT)(_SSBO, index, names[index])
        _check(self.error, "GPU メモリの準備")

        self.offset = -1
        self.run(1)  # shader compilation, upload and warmup excluded from timing
        self.reference = self.read()
        _verify(a, b, memoryview(self.reference).cast("f"), n)

    def run(self, repeats):
        groups = self.n // 32
        for _ in range(repeats):
            self.offset = (self.offset + 1) % (self.n // 4)
            self.shift(self.location, self.offset)
            self.dispatch(groups, groups, 1)
            # Make SSBO writes visible to the next dispatch and to buffer maps.
            self.barrier(0x2000 | 0x0200)
        self.finish()
        _check(self.error, "行列積の実行")

    def read(self):
        ptr = self.map(_SSBO, 0, self.length, 1)  # GL_MAP_READ_BIT
        if not ptr:
            _check(self.error, "計算結果の読み出し")
            raise GPUError("GPU の計算結果を読み出せません。")
        try:
            result = C.string_at(ptr, self.length)
        finally:
            valid = self.unmap(_SSBO)
        _check(self.error, "計算結果の読み出し")
        if not valid:
            raise GPUError("GPU の計算結果を保持できませんでした。")
        return result

    def validate(self):
        # Compare every byte of the rotated result to the checked warmup.
        start = self.offset * 4 * self.n * 4
        if self.read() != self.reference[start:] + self.reference[:start]:
            raise GPUError("GPU の再計算結果が一致しません。測定を中止しました。")


def _measure(kernel, seconds, progress, info):
    repeats = 1
    count = 0
    rates = []
    # Conventional 2*N^3 count: one multiply and one add per inner step.
    work = 2 * kernel.n**3 / 1e9
    elapsed = 0.0
    # Include readback and validation in the score, excluding the callback.
    # Fold a short final fraction into the previous interval.
    while elapsed < seconds:
        begin = perf_counter()
        remaining = seconds - elapsed
        target = remaining if remaining < 1.35 else 1
        completed = 0
        while True:
            before = perf_counter()
            kernel.run(repeats)
            after = perf_counter()
            completed += repeats
            duration = max(1e-6, after - before)
            # Keep GPU submissions short. Adjust towards 40 ms batches.
            repeats = max(1, min(64, 2 * repeats, int(repeats * 0.04 / duration)))
            if after - begin >= target:
                break
        kernel.validate()
        interval = perf_counter() - begin
        elapsed += interval
        count += completed
        rates.append(completed * work / interval)
        if progress is not None:
            progress(dict(info, elapsed=elapsed, gflops=rates[-1]))
    return dict(info, gflops=count * work / elapsed,
                first=rates[0], last=rates[-1], peak=max(rates),
                seconds=elapsed, samples=len(rates), size=kernel.n)


def benchmark(seconds, progress=None):
    """Return synchronized FP32 throughput after one verified warmup."""
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not 1 <= seconds <= 30:
        raise GPUError("測定時間は 1〜30 秒の範囲で指定してください。")
    with _context() as bind:
        info = _hardware(_info(bind))
        return _measure(_Gemm(bind, _SIZE), seconds, progress, info)
