# 基本包已知缺口（隨包揭露）

本表與同目錄的 known-gaps.json 由 scripts/known_gaps.py 產生，兩者列出的元件 id 完全相同。
列出的是版本未知、只有建置宣告，或來源未證明已編入 Windows wheel 的元件。列入本表不代表已取得
再散布核准；它只說明這些元件目前知道什麼、不知道什麼。

共 108 項。

| 義務條目 | 元件 id | 名稱 | 來源或所屬 | 為何未知 |
| --- | --- | --- | --- | --- |
| base-cpython | cpython/libffi | libffi | CPython 3.12.10 官方安裝（_ctypes.pyd） | CPython 官方只宣告建置版本 3.4.4，沒有執行期版本觀測 |
| base-qt | pyside/pyside-setup:sources/shiboken6/libshiboken/qt_attribution.json:0 | Python | Qt 6.12.0 上游來源（QtForPython） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | pyside/pyside-setup:sources/shiboken6/shibokenmodule/files.dir/shibokensupport/signature/qt_attribution.json:0 | Python | Qt 6.12.0 上游來源（QtForPython） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt-native/PySide6/opengl32sw.dll | PySide6/opengl32sw.dll | 外部 Mesa 軟體 OpenGL（PySide6 內附） | 來源未提供版本，模組來自外部 Mesa |
| base-qt | qt/qtbase:src/3rdparty/D3D12MemoryAllocator/qt_attribution.json:0 | D3D12 Memory Allocator | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/VulkanMemoryAllocator/qt_attribution.json:0 | Vulkan Memory Allocator | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/android/qt_attribution.json:0 | Native Style for Android | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/blake2/qt_attribution.json:0 | BLAKE2 (reference implementation) | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/double-conversion/qt_attribution.json:0 | Efficient Binary-Decimal and Decimal-Binary Conversion Routines for IEEE Doubles | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/easing/qt_attribution.json:0 | Easing Equations by Robert Penner | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/emoji-segmenter/qt_attribution.json:0 | Emoji Segmenter | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/forkfd/qt_attribution.json:0 | forkfd | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/freetype/qt_attribution.json:0 | Freetype 2 | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/freetype/qt_attribution.json:1 | Freetype 2 - zlib | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/freetype/qt_attribution.json:2 | Freetype 2 - Bitmap Distribution Format (BDF) support | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/freetype/qt_attribution.json:3 | Freetype 2 - Portable Compiled Format (PCF) support | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/gradle/qt_attribution.json:0 | Gradle wrapper | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/harfbuzz-ng/qt_attribution.json:0 | HarfBuzz-NG | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/icc/qt_attribution.json:0 | sRGB color profile icc file | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/libjpeg/qt_attribution.json:0 | LibJPEG-turbo | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/libpng/qt_attribution.json:0 | LibPNG | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/libpsl/qt_attribution.json:0 | The Public Suffix List | Qt 6.12.0 上游來源（qtnetwork） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/libpsl/qt_attribution.json:1 | libpsl - C library to handle the Public Suffix List | Qt 6.12.0 上游來源（qtnetwork） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/md4/qt_attribution.json:0 | MD4 | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/md4c/qt_attribution.json:0 | MD4C | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/md5/qt_attribution.json:0 | MD5 | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/pcre2/qt_attribution.json:0 | PCRE2 | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/pcre2/qt_attribution.json:1 | PCRE2 - Stack-less Just-In-Time Compiler | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/pixman/qt_attribution.json:0 | Pixman | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/rfc6234/qt_attribution.json:0 | Secure Hash Algorithms SHA-384 and SHA-512 | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/sha1/qt_attribution.json:0 | Secure Hash Algorithm SHA-1 | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/sha3/qt_attribution.json:0 | Secure Hash Algorithm SHA-3 - brg_endian | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/sha3/qt_attribution.json:1 | Secure Hash Algorithm SHA-3 - Keccak | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/siphash/qt_attribution.json:0 | SipHash Algorithm | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/sqlite/qt_attribution.json:0 | SQLite | Qt 6.12.0 上游來源（qtsql） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/tinycbor/qt_attribution.json:0 | TinyCBOR | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wasm/qt_attribution.json:0 | DejaVu Fonts | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/appmenu/qt_attribution.json:0 | Wayland KDE DBus Menu Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/color-management/qt_attribution.json:0 | Wayland Color Management Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/fractional-scale/qt_attribution.json:0 | Wayland Fractional Scale Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/fullscreen-shell/qt_attribution.json:0 | Wayland Fullscreen Shell Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/linux-dmabuf/qt_attribution.json:0 | Wayland Linux Dmabuf V1 Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/linux-dmabuf/qt_attribution.json:1 | Wayland Linux Dmabuf Unstable V1 Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/pointer-gestures/qt_attribution.json:0 | Wayland Pointer Gestures Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/pointer-warp/qt_attribution.json:0 | Wayland Pointer Warp Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/presentation-time/qt_attribution.json:0 | Presentation Time Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/scaler/qt_attribution.json:0 | Wayland Scaler Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/session-management/qt_attribution.json:0 | Wayland Session Management Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/tablet/qt_attribution.json:0 | Wayland Tablet Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/text-input/v1/qt_attribution.json:0 | Wayland Text Input Protocol v1 | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/text-input/v2/qt_attribution.json:0 | Wayland Text Input Protocol v2 | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/text-input/v3/qt_attribution.json:0 | Wayland Text Input Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/viewporter/qt_attribution.json:0 | Wayland Viewporter Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/wayland/qt_attribution.json:0 | Wayland Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/wl-eglstream/qt_attribution.json:0 | Wayland EGLStream Controller Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/wlr-data-control/qt_attribution.json:0 | Wlr Data Control Unstable V1 Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/wp-primary-selection/qt_attribution.json:0 | Wayland Primary Selection Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-activation/qt_attribution.json:0 | Wayland xdg-activation Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-decoration/qt_attribution.json:0 | Wayland xdg-decoration Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-dialog/qt_attribution.json:0 | Wayland Dialog Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-foreign/qt_attribution.json:0 | Wayland XDG Foreign Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-output/qt_attribution.json:0 | Wayland XDG Output Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-shell/qt_attribution.json:0 | Wayland XDG Shell Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-system-bell/qt_attribution.json:0 | Wayland XDG System Bell Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wayland/protocols/xdg-toplevel-icon/qt_attribution.json:0 | Wayland xdg-toplevel-icon Protocol | Qt 6.12.0 上游來源（qtwaylandcompositor） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/3rdparty/wintab/qt_attribution.json:0 | Wintab API | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/xcb/qt_attribution.json:0 | XCB-XInput | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/3rdparty/zlib/qt_attribution.json:0 | Data Compression Library (zlib) | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/corelib/global/qt_attribution.json:0 | tl::expected | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/corelib/kernel/qt_attribution.json:0 | QEventDispatcher on macOS | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/corelib/mimetypes/3rdparty/qt_attribution.json:0 | Apache Tika MimeType Definitions | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/corelib/text/qt_attribution.json:0 | Unicode Character Database (UCD) | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/corelib/text/qt_attribution.json:1 | Unicode Common Locale Data Repository (CLDR) | Qt 6.12.0 上游來源（qtcore） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/dbus/qt_attribution.json:0 | libdbus-1 headers | Qt 6.12.0 上游來源（qtdbus） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/gui/opengl/qt_attribution.json:0 | OpenGL Headers | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/gui/opengl/qt_attribution.json:1 | OpenGL ES 2 Headers | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/gui/painting/qt_attribution.json:0 | Anti-aliasing rasterizer from FreeType 2 | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/gui/painting/qt_attribution.json:1 | Smooth Scaling Algorithm | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/gui/painting/qt_attribution.json:2 | X Server helper | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/gui/rhi/qt_attribution.json:0 | Mipmap generator for D3D12 | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/gui/text/qt_attribution.json:0 | Adobe Glyph List For New Fonts | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/gui/util/qt_attribution.json:0 | XSVG | Qt 6.12.0 上游來源（qtsvg） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtbase:src/gui/vulkan/qt_attribution.json:0 | Vulkan API Registry | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtbase:src/plugins/platforms/cocoa/qt_attribution.json:0 | Cocoa Platform Plugin | Qt 6.12.0 上游來源（qtgui） | Qt 上游來源未宣告版本 |
| base-qt | qt/qtimageformats:src/3rdparty/libtiff/qt_attribution.json:0 | TIFF Software Distribution (libtiff) | Qt 6.12.0 上游來源（qtimageformats） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-qt | qt/qtimageformats:src/3rdparty/libwebp/qt_attribution.json:0 | WebP (libwebp) | Qt 6.12.0 上游來源（qtimageformats） | Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel |
| base-wheels-cffi | cffi/libffi | libffi（上游建置慣例併入 _cffi_backend） | wheel cffi 2.1.1 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-cryptography | cryptography/rust-dependencies | Rust 相依套件（推定靜態併入 _rust.pyd） | wheel cryptography 50.0.2 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-lxml | lxml/libexslt | libexslt | wheel lxml 6.1.3 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-lxml | lxml/libiconv | iconv（libiconv） | wheel lxml 6.1.3 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-lxml | lxml/zlib | zlib（lxml 所附） | wheel lxml 6.1.3 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-numpy | numpy/gcc-runtime-libgfortran | GCC runtime library（libgfortran） | wheel numpy 2.5.4 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-numpy | numpy/numpy-bundled-sources | numpy 內附第三方原始碼（highway、x86-simd-sort、pocketfft、libdivide、svml、dragon4、pythoncapi-compat、lapack_lite、random 種子演算法） | wheel numpy 2.5.4 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-onnxruntime | onnxruntime/onnxruntime-third-party-superset | ONNX Runtime 第三方聲明（建置超集） | wheel onnxruntime 1.31.1 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pandas | pandas/pandas-bundled-notices | pandas 內附其他第三方（LICENSES 目錄所列：klib、ultrajson、xsimd、numpy 等） | wheel pandas 3.1.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pillow | pillow/fribidi | FriBidi（雙向文字） | wheel pillow 13.0.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pillow | pillow/libyuv | libyuv（影像縮放） | wheel pillow 13.0.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pillow | pillow/raqm | Raqm（文字排版） | wheel pillow 13.0.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/abseil | Abseil | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/fast-float | fast_float（pdfium 內附） | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/freetype | FreeType | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/icu | ICU | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/libjpeg-turbo | libjpeg-turbo | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/libopenjpeg | OpenJPEG | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/libpng | libpng | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/llvm-libc | LLVM libc | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/simdutf | simdutf | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |
| base-wheels-pypdfium2 | pypdfium2/zlib | zlib（pdfium 內附） | wheel pypdfium2 5.14.0 | wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本 |

## CPU 選配元件已知缺口（B3-5）

本節用固定 CPU 候選的來源盤點列出仍待核對的缺口，並另列目前 Windows inventory 的補充原文。補件不代表固定候選已包含新原文，也不變更再散布狀態。B3-9 將重核實際隨包檔案和本揭露的 SHA-256。

### 已準備隨新包保留的補充原文

原文路徑相對於 licenses/windows。PaddleOCR 與 RapidOCR 的 Apache-2.0 原文綁 rapidocr-onnxruntime。PyYAML 補 LibYAML 0.2.5，pyclipper 補 Clipper 標頭與 BSL-1.0，Pillow 補 libaom 授權與 PATENTS、dav1d 及 Raqm。OpenCV 補 zlib、libpng 及 Intel ITT BSD-3-Clause，ITT 版本仍為建置宣告（B3-1、B3-2a／2b／2c）。

| 擁有者 | wheel 版本 | 原文 | SHA-256 | 來源 |
| --- | --- | --- | --- | --- |
| cryptography | 50.0.2 | supplemental/cryptography.txt | 7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a | https://raw.githubusercontent.com/openssl/openssl/af1775b60dfa141a4ad762585052cabeb9f37e9e/LICENSE.txt |
| flatbuffers | 25.12.19 | supplemental/flatbuffers.txt | cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30 | https://raw.githubusercontent.com/google/flatbuffers/7e163021e59cca4f8e1e35a7c828b5c6b7915953/LICENSE |
| opencv-python | 5.0.0.93 | supplemental/opencv-ittapi-bsd3.txt | cf48cdd9ed87c2031b68fb1b9f4cfb55d00dcf815b21a30bf8304aa1e5e6f76a | https://raw.githubusercontent.com/intel/ittapi/854e7c6c95efa4d9a06f5ce88a202561f1bf68e8/LICENSES/BSD-3-Clause.txt |
| opencv-python | 5.0.0.93 | supplemental/opencv-libpng.txt | bdb0a645ea18c60507d0368379b1ac5474b92255fcc2d115e07486a7672ba526 | https://raw.githubusercontent.com/pnggroup/libpng/95ab3fdca83ea294efd3b092e9a53c5a39886444/LICENSE |
| opencv-python | 5.0.0.93 | supplemental/opencv-zlib.txt | e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2 | https://raw.githubusercontent.com/madler/zlib/da607da739fa6047df13e66a2af6b8bec7c2a498/LICENSE |
| pillow | 13.0.0 | supplemental/dav1d.txt | dd92c3c2247c5651606fc23a5e2d6a1ebc5ace9a3e49cbde0e12f05ad1cb1ee5 | https://raw.githubusercontent.com/videolan/dav1d/b546257f770768b2c88258c533da38b91a06f737/COPYING |
| pillow | 13.0.0 | supplemental/libaom-PATENTS.txt | 661fb8e504744e95587b556b94a58343448300606a41bea8c7a9b97125696e61 | https://aomedia.googlesource.com/aom/+/03087864cf4bea6abb0d28f95cf7843511413d8f/PATENTS?format=TEXT |
| pillow | 13.0.0 | supplemental/libaom.txt | 4764a286d8b2faeaf42f4418e7d7a28d58fc8fd4d00a3d0a7f44b0a4099de7f2 | https://aomedia.googlesource.com/aom/+/03087864cf4bea6abb0d28f95cf7843511413d8f/LICENSE?format=TEXT |
| pillow | 13.0.0 | supplemental/raqm.txt | f6baa5c872ed0c35cde377735f930d97a23e08065d87cf34d766b3aad5beed1e | https://raw.githubusercontent.com/HOST-Oman/libraqm/08ee1537e63f93bf926498e12b12ed15ee383216/COPYING |
| pyclipper | 1.4.0 | supplemental/bsl-1.0.txt | c9bff75738922193e67fa726fa225535870d2aa1059f91452c411736284ad566 | https://raw.githubusercontent.com/boostorg/boost/1bed2b0712b2119f20d66c5053def9173c8462a5/LICENSE_1_0.txt |
| pyclipper | 1.4.0 | supplemental/clipper-header.txt | 8fa62835d1b88be098193df53e921475d6a7119a3f3de8046eed81b9ffa23f67 | https://raw.githubusercontent.com/fonttools/pyclipper/f998920369565dca56d346bb30c5741e273f0b9b/src/clipper.hpp |
| pyyaml | 6.0.3 | supplemental/libyaml.txt | c40112449f254b9753045925248313e9270efa36d226b22d82d4cc6c43c57f29 | https://raw.githubusercontent.com/yaml/libyaml/2c891fc7a770e8ba2fec34fc6b545c672beb37e6/License |
| rapidocr-onnxruntime | 1.4.4 | supplemental/paddleocr.txt | ff6311c56c1b22c9209c96cc8afc16da91c24ee55a15e14ebc46fe1960dbd856 | https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/07603421c20a96bb94bb87d0c4211032527ae706/LICENSE |
| rapidocr-onnxruntime | 1.4.4 | supplemental/rapidocr-onnxruntime.txt | 3e0af25fdd06aa9586ae97adb00ea927ebe5a3805ac77d2d3a81ce5f55693333 | https://raw.githubusercontent.com/RapidAI/RapidOCR/86ae3f5079df3422c1829cd84baf19bc8a7a9453/LICENSE |

### 固定 CPU 候選的來源缺口

| 義務條目 | 元件 id | 名稱 | 來源或所屬 | 目前狀態 | 依據與待核對事項 |
| --- | --- | --- | --- | --- | --- |
| cpu-cpython | cpython/libffi | libffi | CPython 3.12.10 官方安裝（_ctypes.pyd） | 待確認 | CPython 官方只宣告建置版本 3.4.4，沒有執行期版本觀測 |
| cpu-wheels | numpy/gcc-runtime-libgfortran | GCC runtime library（libgfortran） | wheel numpy 2.5.4 | 待確認 | 靜態併入 OpenBLAS DLL，無獨立 DLL。wheel 內有 GPL-3.0 與 GCC-exception-3.1 原文，精確版本與最終連結範圍待核對（B3-2b）。 |
| cpu-wheels | numpy/numpy-bundled-sources | numpy 內附第三方原始碼（highway、x86-simd-sort、pocketfft、libdivide、svml、dragon4、pythoncapi-compat、lapack_lite、random 種子演算法） | wheel numpy 2.5.4 | 待確認 | wheel 內已有原文，個別內含原始碼的版本仍待核對（B3-2b）。 |
| cpu-wheels | onnxruntime/onnxruntime-third-party-superset | ONNX Runtime 第三方聲明（建置超集） | wheel onnxruntime 1.31.1 | 待確認 | wheel 內有 MIT LICENSE 與 ThirdPartyNotices.txt。聲明涵蓋建置超集，實際併入的個別成員及其版本仍待逐成員比對（B3-2b）。 |
| cpu-wheels | opencv-python/ipp-icv | Intel IPP ICV | wheel opencv-python 5.0.0.93 | 待確認 | wheel 原文段標示 2021 Update 10，建置宣告為 2026.0.0。原文是否涵蓋該版、實際版本觀測留待 B3-9（B3-2b）。 |
| cpu-wheels | opencv-python/libjpeg-turbo | libjpeg-turbo | wheel opencv-python 5.0.0.93 | 待確認 | 固定候選盤點仍列為版本或範圍未知，B3-9 重新核對。 |
| cpu-wheels | opencv-python/libpng | libpng | wheel opencv-python 5.0.0.93 | 待確認 | B3-2b 已補 libpng 1.6.57 原文。版本依據為建置設定、二進位字串與 PE 匯入，固定目錄的版本欄留待 B3-9 重核。 |
| cpu-wheels | opencv-python/libtiff | LibTIFF | wheel opencv-python 5.0.0.93 | 待確認 | 固定候選盤點仍列為版本或範圍未知，B3-9 重新核對。 |
| cpu-wheels | opencv-python/libwebp | libwebp | wheel opencv-python 5.0.0.93 | 待確認 | 固定候選盤點仍列為版本或範圍未知，B3-9 重新核對。 |
| cpu-wheels | opencv-python/openjpeg | OpenJPEG | wheel opencv-python 5.0.0.93 | 待確認 | 固定候選盤點仍列為版本或範圍未知，B3-9 重新核對。 |
| cpu-wheels | opencv-python/protobuf | Protobuf | wheel opencv-python 5.0.0.93 | 待確認 | 固定候選盤點仍列為版本或範圍未知，B3-9 重新核對。 |
| cpu-wheels | opencv-python/zlib | zlib | wheel opencv-python 5.0.0.93 | 待確認 | B3-2b 已補 zlib 1.3.2 原文。版本依據為建置設定、二進位字串與 PE 匯入，固定目錄的版本欄留待 B3-9 重核。 |
| cpu-wheels | pillow/fribidi | FriBidi（雙向文字） | wheel pillow 13.0.0 | 待確認 | B3-2a 查明 wheel 只有載入外部 FriBidi 的 shim，FriBidi DLL 未隨 wheel 提供。保留固定目錄舊列，B3-9 重核。 |
| cpu-wheels | pillow/libyuv | libyuv（影像縮放） | wheel pillow 13.0.0 | 待確認 | B3-2a 確認輪內已有 BSD 條文，建置設定指向提交 644251f2，未取得執行期版本。依 2026-11-22 決定不補 PATENTS。 |
| cpu-wheels | pillow/raqm | Raqm（文字排版） | wheel pillow 13.0.0 | 待確認 | B3-2a 已補 Raqm 0.11.0 MIT 原文。wheel SBOM 與上游建置設定提供版本依據，Pillow 有自有補丁，Windows 執行期未取得版本。 |

OpenCV Orbbec 已在 hosted Windows 觀測（B3-9d）。建置宣告為 Orbbec: YES，但當次載入清單未觀測到獨立 Orbbec 模組。未接硬體，仍不能排除靜態併入或其他時間載入。wheel 的 Orbbec 原文段只說明 macOS arm64（B3-2b）。

### PP-OCR 模型授權（使用者決定 A）

使用者選 A，接受 PaddleOCR 與 RapidOCR 的 Apache-2.0 涵蓋作為此項揭露的依據，隨 CPU 元件附兩份原文。兩個 PP-OCRv4 原始權重及三個 ONNX 轉檔的授權未逐檔確認。專案原文不代替權重授權證明。RapidOCR 的 config.yaml 屬於套件設定，沒有模型權重。本表以固定候選附件為準，模型替換及其授權需於 B3-6／B3-9 重新核對。

| 模型檔 | Paddle 模型 | 固定候選 SHA-256 | 授權狀態 | 未確認原因 |
| --- | --- | --- | --- | --- |
| ch_PP-OCRv4_det_infer.onnx | PP-OCRv4 mobile det | d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9 | 轉檔授權未逐檔確認 | PaddleOCR 專案 Apache-2.0 原文已取得；ZIP 中沒有各檔 LICENSE 或 NOTICE。套件的授權宣告不足以獨立確認模型權重的適用範圍。 PaddleOCR 官方索引與 RapidOCR 的 Paddle 鏡像辨識模型家族；此轉檔的作者、當時使用的原始封存 SHA、工具版本及參數沒有逐檔建置紀錄。 |
| ch_PP-OCRv4_rec_infer.onnx | PP-OCRv4 mobile rec | 48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b | 轉檔授權未逐檔確認 | PaddleOCR 專案 Apache-2.0 原文已取得；ZIP 中沒有各檔 LICENSE 或 NOTICE。套件的授權宣告不足以獨立確認模型權重的適用範圍。 PaddleOCR 官方索引與 RapidOCR 的 Paddle 鏡像辨識模型家族；此轉檔的作者、當時使用的原始封存 SHA、工具版本及參數沒有逐檔建置紀錄。 |
| ch_ppocr_mobile_v2.0_cls_infer.onnx | PP-OCR mobile v2.0 angle cls | e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c | 轉檔授權未逐檔確認 | PaddleOCR 協作者 tink2123 在 issue #8780 回覆「They all under Apache-2.0」，指涉的模型範圍待確認。 PaddleOCR 官方索引與 RapidOCR 的 Paddle 鏡像辨識模型家族；此轉檔的作者、當時使用的原始封存 SHA、工具版本及參數沒有逐檔建置紀錄。 |

### PP-OCRv6 small 識別模型（B3-6c2）

受管 CPU 選配元件已準備改用 PP-OCRv6 small 識別模型，v4 識別模型暫與之並存，待真實簡中掃描驗證後才移除。開發用非受管 onnx 後端仍用 v4。下表的大小與 SHA-256 是 pin 的固定值，已與 b3b5 官方核對證據及檔案位元組核對；實際隨包檔案的 Windows 核對留待 B3-9。

固定來源：`PaddlePaddle/PP-OCRv6_small_rec_onnx`，revision `b8f84f0b80c529de40b4fbb3544b84fa7233a513`。

| 檔案 | 來源或用途 | 大小（bytes） | SHA-256 |
| --- | --- | --- | --- |
| ONNX 模型（隨包名 ppocrv6-small-rec.onnx） | inference.onnx | 21159378 | 5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634 |
| 字表（隨包名 ppocrv6-small-rec-keys.txt） | 由 inference.yml 推導 | 74947 | b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d |
| 設定檔（僅推導字表，不隨包） | inference.yml | 150579 | ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1 |
| 授權附件 PaddleOCR-LICENSE.txt | PaddleOCR 專案 LICENSE 副本 | 11376 | 3840c5c0c61c294264d2dd77b8777be6ddd90121ef4e0e64abcd22edea581d6e |
| 模型說明 MODEL-NOTICE.md | 本揭露的來源說明 | 3812 | d1d339037ee2965ad568a95863881d5a48c8d1d98f5c54feab171073fc1d8138 |

授權狀態：

| 項目 | 狀態 |
| --- | --- |
| 揭露依據 | 模型卡宣告 Apache-2.0（使用者 2026-12-04 決定，僅限受管 CPU ZIP 揭露）；附 PaddleOCR Apache-2.0 原文，見上表授權附件 |
| LICENSE 連結現況 | 待確認 |
| 逐檔授權 | 待確認 |
| 轉檔授權 | 待確認 |
| 字表授權範圍 | 待確認 |
