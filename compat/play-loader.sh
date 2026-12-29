# Sourced by firefox.sh for the Google Play build of Termux, ARM64 only.
# Android executes the loader shipped in the APK. For the build we need its
# symbols for loader-info.awk. Some Gradle versions remove the symbol table.
prepare_play_loader() {
    local input=$1 tree=$2
    local asset=libproot-loader-aarch64-5.1.107.80-0.so
    local base=https://github.com/termux-play-store/termux-packages/releases/download/proot-2026.06.21-r1
    # Published in termux-play-store/termux-apps, termux-app/build.gradle.kts.
    local digest=f7e3211e4c210c2a39a1f22b7f38666d99aee172fd009c0d19b84108cf20bb42
    local reference=$tree/src/loader/loader
    if [[ $(sha256sum <"$input") == "$digest  -" ]]; then
        cp "$input" "$reference"
    else
        echo 'Google Play 版のローダーを確認します。公式の同じ版からビルド用の情報を取得します。'
        curl -qfsSL --proto '=https' --proto-redir '=https' --max-time 45 \
            --max-filesize 1048576 -o "$reference" "$base/$asset"
        [[ $(sha256sum <"$reference") == "$digest  -" ]] || die 'ローダーの検証に失敗しました。'
        # Compare the actual ARM64 text sections even if the APK strips symbols.
        objcopy -O binary --only-section=.text "$input" "$tree/app-text"
        objcopy -O binary --only-section=.text "$reference" "$tree/ref-text"
        [[ -s $tree/app-text && $(sha256sum <"$tree/app-text") == "$(sha256sum <"$tree/ref-text")" ]] ||
            die 'アプリのローダーと対応する版が違います。変更せずに終了します。'
    fi
    readelf -Ws "$reference" > "$tree/symbols"
    grep -Eq '[[:space:]]_start$' "$tree/symbols" &&
        grep -Eq '[[:space:]]pokedata_workaround$' "$tree/symbols" ||
        die 'ローダーのビルド情報を確認できません。'
    # Match the official Play recipe (packages/proot/src-execve-enter.c.patch).
    sed -i -e 's@getenv("PROOT_LOADER") ?: PROOT_UNBUNDLE_LOADER "/loader"@PROOT_UNBUNDLE_LOADER "/libproot-loader.so"@' \
        -e 's@getenv("PROOT_LOADER_32") ?: PROOT_UNBUNDLE_LOADER "/loader32"@PROOT_UNBUNDLE_LOADER "/libproot-loader32.so"@' \
        "$tree/src/execve/enter.c"
    grep -Fq 'return PROOT_UNBUNDLE_LOADER "/libproot-loader.so";' "$tree/src/execve/enter.c" ||
        die 'Google Play 版のローダーを設定できません。'
}
