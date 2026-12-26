# -*- mode: python ; coding: utf-8 -*-
# Freezes run_server.py into dist/avatar-mcp-backend.exe. Run through native/build.ps1.
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

datas = [("src/avatarmcp", "avatarmcp")]
# Packages that read their own version or entry points at import time.
for pkg in ("fastmcp", "fastmcp-slim", "mcp", "opentelemetry-api", "email-validator", "pydantic", "fastapi", "uvicorn"):
    try:
        datas += copy_metadata(pkg)
    except Exception as exc:
        print(f"no metadata for {pkg}: {exc}")

a = Analysis(
    ["run_server.py"],
    pathex=["src"],
    datas=datas,
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.asyncio",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.httptools_impl",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "_strptime",
        "_datetime",
        "cachetools",
        "joserfc",
        "joserfc.jwk",
        "joserfc.jwt",
        *collect_submodules("avatarmcp.tools"),
        *collect_submodules("avatarmcp.chat_tools"),
    ],
    excludes=["tkinter", "setuptools", "pip", "wheel", "test", "tests", "_distutils_hack"],
    noarchive=True,
)

# The package folder is copied as data: leave editor backups and bytecode out.
a.datas = [d for d in a.datas if ".bak" not in d[0] and "__pycache__" not in d[0]]

# Heavy packages nothing here needs. Compared by top-level name: a substring match on
# "scipy" also drops numpy's own numpy.libs/libscipy_openblas DLL. Pillow is needed.
SKIP = {
    "torch", "playwright", "bitsandbytes", "llvmlite", "pyarrow", "pymupdf", "grpc", "numba", "cython",
    "azure", "boto3", "botocore", "matplotlib", "pandas", "scipy", "scipy.libs", "sklearn", "onnxruntime",
}
a.binaries = [b for b in a.binaries if b[0].replace("\\", "/").split("/")[0].lower() not in SKIP]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    name="avatar-mcp-backend",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
