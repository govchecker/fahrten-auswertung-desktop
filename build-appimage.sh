#!/bin/sh
# Baut die AppImage dist/Fahrten-Auswertung-<Version>-linux-x86_64.AppImage.
# Die Version kommt aus dem letzten Git-Tag (v1.2.3 -> 1.2.3) oder aus der Variable VERSION.
#
# Gebaut wird in einem Ubuntu-22.04-Container (Docker). So laufen die mitgelieferten
# Bibliotheken auch auf älteren Systemen wie Linux Mint 21 und nicht nur auf dem
# Rechner, auf dem gebaut wurde. Ohne Docker (z. B. in GitHub Actions auf ubuntu-22.04):
#   ./build-appimage.sh --nativ
set -eu
cd "$(dirname "$0")"

PYTHON_VERSION=3.12
UBUNTU=ubuntu:22.04
VERSION=${VERSION:-$(git describe --tags --always 2>/dev/null || echo dev)}
VERSION=${VERSION#v}

if [ "${1:-}" != "--nativ" ]; then
    exec docker run --rm -v "$PWD:/src" -w /src -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
        -e VERSION="$VERSION" \
        "$UBUNTU" sh -c 'apt-get update -qq &&
            DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
                ca-certificates curl file libxcb-cursor0 >/dev/null &&
            ./build-appimage.sh --nativ &&
            chown -R "$HOST_UID:$HOST_GID" build dist'
fi

export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
# Im Container gibt es kein FUSE, die Werkzeug-AppImages entpacken sich deshalb selbst.
export APPIMAGE_EXTRACT_AND_RUN=1

BUILD="$PWD/build"
APPDIR="$BUILD/AppDir"
rm -rf "$APPDIR" dist && mkdir -p "$BUILD" dist

# 1. Fertiges, verschiebbares Python (https://github.com/niess/python-appimage)
if [ ! -f "$BUILD/python.AppImage" ]; then
    url=$(curl -fsSL "https://api.github.com/repos/niess/python-appimage/releases/tags/python$PYTHON_VERSION" |
        grep -o "https://[^\"]*-manylinux2014_x86_64.AppImage" | head -n1)
    curl -fsSL -o "$BUILD/python.AppImage" "$url"
fi
chmod +x "$BUILD/python.AppImage"
(cd "$BUILD" && rm -rf squashfs-root && ./python.AppImage --appimage-extract >/dev/null && mv squashfs-root "$APPDIR")
PY="$APPDIR/opt/python$PYTHON_VERSION/bin/python$PYTHON_VERSION"
[ -x "$PY" ] || { echo "Python nicht gefunden: $PY" >&2; exit 1; }

# 2. Abhängigkeiten und App
"$PY" -m pip install -q --no-warn-script-location --no-compile -r requirements.txt
SITE=$("$PY" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
QT="$SITE/PySide6/Qt"

mkdir -p "$APPDIR/opt/fahrten-auswertung"
cp -r app.py desktop.py auswertung.py export.py feiertage.py formular.py geocode.py fahrten-auswertung.svg \
    templates static "$APPDIR/opt/fahrten-auswertung/"
# Die Versionsnummer, die die App in der Titelleiste anzeigt
echo "$VERSION" > "$APPDIR/opt/fahrten-auswertung/VERSION"

# 3. Qt-Teile entfernen, die die App nicht braucht (spart mehrere hundert MB)
for muster in Qt3D Quick3D Multimedia SpatialAudio Designer Charts DataVisualization Graphs \
    Bluetooth Nfc Sensors SerialBus SerialPort Scxml StateMachine RemoteObjects TextToSpeech \
    VirtualKeyboard Location Help UiTools Test HttpServer Lottie; do
    find "$SITE/PySide6" -name "*${muster}*" -prune -exec rm -rf {} +
done
for weg in examples include typesystems glue doc assistant designer linguist lupdate lrelease \
    qmlls qmllint qmlformat; do
    rm -rf "$SITE/PySide6/$weg"
done
rm -f "$SITE"/PySide6/*.pyi
find "$QT/translations" -type f ! -name "*_de.qm" ! -name "*_en.qm" ! -name "*.pak" -delete 2>/dev/null || true
find "$QT/translations/qtwebengine_locales" -type f ! -name "de.pak" ! -name "en-US.pak" -delete 2>/dev/null || true

# 4. Qt braucht für X11 libxcb-cursor, das z. B. auf Linux Mint nicht immer installiert ist
for lib in libxcb-cursor.so.0 libxcb-image.so.0 libxcb-render-util.so.0 libxcb-util.so.1; do
    pfad=$(ldconfig -p | awk -v l="$lib" '$1 == l && /x86-64/ {print $NF; exit}')
    [ -n "$pfad" ] && cp -L "$pfad" "$QT/lib/"
done

# 5. Starter, Symbol und Desktop-Datei
rm -f "$APPDIR"/AppRun "$APPDIR"/*.desktop "$APPDIR"/*.png "$APPDIR"/.DirIcon
rm -rf "$APPDIR/usr/share/applications" "$APPDIR/usr/share/metainfo"
cat > "$APPDIR/AppRun" <<EOF
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"

# Zertifikate für die Adresssuche (OpenStreetMap): bevorzugt die des Systems
for f in /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt /etc/ssl/cert.pem \
         "\$HERE/opt/_internal/certs.pem"; do
    [ -f "\$f" ] && export SSL_CERT_FILE="\$f" && break
done

# Ubuntu/Mint verbieten AppImages die Namensräume für die Chromium-Sandbox. Die App zeigt
# nur ihre eigenen, lokalen Seiten an.
export QTWEBENGINE_DISABLE_SANDBOX=1
# Datei-Dialoge über das System (KDE- bzw. GTK-Dialog), Plugins des Systems passen nicht.
export QT_QPA_PLATFORMTHEME=xdgdesktopportal
unset PYTHONHOME PYTHONPATH QT_PLUGIN_PATH QML2_IMPORT_PATH

exec "\$HERE/opt/python$PYTHON_VERSION/bin/python$PYTHON_VERSION" -E -s "\$HERE/opt/fahrten-auswertung/desktop.py" "\$@"
EOF
chmod +x "$APPDIR/AppRun"
cp fahrten-auswertung.desktop fahrten-auswertung.svg "$APPDIR/"
ln -sf fahrten-auswertung.svg "$APPDIR/.DirIcon"
mkdir -p "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/scalable/apps"
cp fahrten-auswertung.desktop "$APPDIR/usr/share/applications/"
cp fahrten-auswertung.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/"

# Das mitgelieferte Python enthält Ordner nur für den Besitzer (0700); die AppImage
# muss aber für jeden Benutzer lesbar sein.
chmod -R a+rX "$APPDIR"
"$PY" -E -s -c "import flask, openpyxl, xlrd, PySide6.QtCore; print('Python und Pakete ok, Qt', PySide6.QtCore.qVersion())"
du -sh "$APPDIR"

# 6. Packen (https://github.com/AppImage/appimagetool)
if [ ! -f "$BUILD/appimagetool" ]; then
    curl -fsSL -o "$BUILD/appimagetool" \
        https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
fi
chmod +x "$BUILD/appimagetool"
ZIEL="dist/Fahrten-Auswertung-$VERSION-linux-x86_64.AppImage"
ARCH=x86_64 VERSION="$VERSION" "$BUILD/appimagetool" --comp zstd -n "$APPDIR" "$ZIEL"
echo "Fertig: $ZIEL"
