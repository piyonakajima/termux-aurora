"""An opt-in Codex project reader with draft review. No shell or network server."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))  # launched with python -I
from project_files import Project

SERVER = "aurora_project"
INSTRUCTIONS = (
    "The user selected a project in Aurora. Use project_list and project_read "
    "for relative paths. Check AGENTS.md instructions before making proposals. "
    "project_propose stages a complete text file for the user to review after exit. "
    "No shell is available. Never claim a proposal has been applied."
)


def config(root, drafts=None):
    """Per-invocation configuration. Never touch the user's Codex config."""
    args = ["-I", str(HERE), "--stdio", str(root)]
    if drafts is not None:
        args.append(str(drafts))
    options = {"command": "/usr/bin/python3", "args": args, "required": True,
               "startup_timeout_sec": 20}
    flags = ["-c", "features.shell_tool=false"]
    for key, value in options.items():
        flags += ["-c", f"mcp_servers.{SERVER}.{key}=" + json.dumps(value, ensure_ascii=False)]
    return flags


def tools(drafts):
    specs = [
        ("project_list", "List a project directory. Use an empty path for the root.", ["path"]),
        ("project_read", "Read UTF-8 text in the selected project.", ["path"]),
    ]
    if drafts:
        specs.append(("project_propose", "Stage the complete new UTF-8 text for a file. "
                      "Requires user review after Codex exits. Does not edit the project.",
                      ["path", "text"]))
    return [dict(name=name, description=description,
                 inputSchema=dict(type="object", additionalProperties=False, required=keys,
                                  properties={k: {"type": "string"} for k in keys}),
                 annotations=dict(readOnlyHint=name != "project_propose",
                                  destructiveHint=False, openWorldHint=False))
            for name, description, keys in specs]


def respond(method, params, project, drafts):
    if method == "initialize":
        return dict(protocolVersion=params["protocolVersion"], capabilities={"tools": {}},
                    serverInfo={"name": SERVER, "version": "1.0"},
                    instructions=INSTRUCTIONS if drafts else "Read only the requested file with project_read.")
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tools(drafts)}
    if method != "tools/call":
        raise KeyError(method)
    name = params["name"]
    args = params.get("arguments", {})
    try:
        if not isinstance(args, dict) or not all(isinstance(v, str) for v in args.values()):
            raise ValueError()
        if name == "project_list" and set(args) <= {"path"}:
            text = project.list(args.get("path", ""))
        elif name == "project_read" and set(args) == {"path"}:
            text = project.read(args["path"])
        elif drafts and name == "project_propose" and set(args) == {"path", "text"}:
            text = project.propose(args["path"], args["text"])
        else:
            raise ValueError()
        return {"content": [{"type": "text", "text": text}]}
    except (OSError, ValueError):
        return {"isError": True, "content": [{"type": "text",
                "text": "Unavailable file, disallowed path or invalid arguments."}]}


def serve(root, drafts=None):
    project = Project(root, drafts)
    while line := sys.stdin.buffer.readline(1024 * 1024):
        if not line.endswith(b"\n"):
            return 1
        response = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise ValueError()
            if "id" not in request:
                continue
            response["id"] = request["id"]
            response["result"] = respond(request["method"], request.get("params", {}),
                                         project, drafts is not None)
        except (ValueError, TypeError, AttributeError, RecursionError):
            response["error"] = {"code": -32602, "message": "Invalid request"}
        except KeyError:
            response["error"] = {"code": -32601, "message": "Unknown method or missing parameter"}
        print(json.dumps(response), flush=True)
    return 0


def project_root():
    base = Path.home() / "Projects"
    if base.is_symlink():
        raise ValueError()
    base.mkdir(exist_ok=True)
    root = Path.cwd()
    if root in (Path.home(), base):
        root = base / "AuroraFiles"
        root.mkdir(mode=0o700, exist_ok=True)
    if (root.resolve() != root or not root.is_relative_to(base) or root == base
            or any(p.startswith(".") or not p.isprintable() for p in root.relative_to(base).parts)):
        raise ValueError()
    return root


def launch():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return 2
    try:
        root = project_root()
    except (ValueError, OSError):
        print("Debian の ~/Projects 内で、作業するフォルダを一つ選んでください。")
        return 2
    print("Codex ファイルモード", root)
    print("この中のテキストを Codex に共有できます。機密情報は入れないでください。")
    print("シェルは使いません。/exit の後、差分を確認して保存するファイルを選びます。")
    if input("このフォルダを開きますか？ [y/N] ").strip().lower() != "y":
        return 0
    with tempfile.TemporaryDirectory(prefix="aurora-files-", dir="/tmp") as tmp:
        scratch = Path(tmp) / "session"
        scratch.mkdir()
        drafts = Path(tmp) / "drafts"
        drafts.mkdir(mode=0o700)
        project = Project(root, drafts)
        # All project access by the adapter goes through the selected directory.
        # The terminal itself opens in a separate, empty working directory.
        status = subprocess.run(["codex", "--no-daemon", "--sandbox", "read-only",
                                 "-c", "project_doc_max_bytes=0", *config(root, drafts)],
                                cwd=scratch, env={**os.environ, "PWD": str(scratch)}).returncode
        if status == 0:
            project.review()
            if project.failed_saves:
                # A nonzero result keeps Aurora Dev's xterm open for review.
                print(f"指定した保存先に反映できなかった変更案が {project.failed_saves} 件あります。")
                return 1
        else:
            print("Codex が異常終了したため、変更案を反映しませんでした。")
        return status


if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--stdio":
        sys.exit(serve(*map(Path, sys.argv[2:])))
    if len(sys.argv) != 1:
        sys.exit(2)
    try:
        sys.exit(launch())
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
    except (OSError, ValueError):
        sys.exit("作業フォルダと Codex のインストール状態を確認してください。")
