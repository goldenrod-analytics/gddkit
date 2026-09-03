#!/bin/bash
V="$1"; NP="$2"; TAG="$3"
D=".venv-t"
rm -rf "$D"
uv venv --python 3.11 "$D" >/dev/null 2>&1
P="$D/Scripts/python.exe"; [ -f "$P" ] || P="$D/bin/python"
if ! uv pip install --python "$P" --quiet "xarray==$V" "numpy$NP" dask pandas >/dev/null 2>&1; then
  echo "xarray=$V $TAG INSTALL_FAIL"; rm -rf "$D"; return 2>/dev/null; exit 0
fi
R=$("$P" xarray_floor_probe.py 2>&1 | tail -1)
case "$R" in xarray=*) echo "$R" ;; *) echo "xarray=$V $TAG IMPORT_FAIL" ;; esac
rm -rf "$D"
