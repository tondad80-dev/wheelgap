import base64
import hashlib
import pathlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

root = pathlib.Path("kit")
out = root / "bin"
out.mkdir(parents=True, exist_ok=True)
model = pathlib.Path("weights.gguf").absolute()

def fetch(url, target, algo, expected):
    digest = hashlib.new(algo)
    with urllib.request.urlopen(url, timeout=90) as response, target.open("wb") as stream:
        while chunk := response.read(2 << 20):
            digest.update(chunk)
            stream.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"Checksum mismatch for {target.name}")

def extract(src, dest):
    with dest.open("wb") as f:
        shutil.copyfileobj(src, f)
    dest.chmod(0o755)

with tempfile.TemporaryDirectory() as work:
    tmp = pathlib.Path(work)
    fetch("https://github.com/ggml-org/llama.cpp/releases/download/b7012/llama-b7012-bin-ubuntu-x64.zip",
          tmp / "llama.zip", "sha256", "03e9f1518a6a01c2566aa4753bffd9f994243ca07bb1b557749b00136186eaf8")
    with zipfile.ZipFile(tmp / "llama.zip") as archive:
        for entry in archive.infolist():
            name = pathlib.PurePosixPath(entry.filename).name
            if not entry.is_dir() and (name == "llama-server" or name.startswith("lib")):
                with archive.open(entry) as src:
                    extract(src, out / name)
    npm_hash = "SUQS023u46+2+wMUej1Cm8VSFpHUd2c6cO4m2r7suRaCgrdIjR1iXr7ebl31xb/gHzaYS65xnj1fxRqHpzhU1A=="
    fetch("https://registry.npmjs.org/opencode-linux-x64/-/opencode-linux-x64-1.19.6.tgz",
          tmp / "opencode.tgz", "sha512", base64.b64decode(npm_hash).hex())
    with tarfile.open(tmp / "opencode.tgz") as archive:
        member, = [e for e in archive if e.isfile() and pathlib.PurePosixPath(e.name).name == "opencode"]
        with archive.extractfile(member) as src:
            extract(src, out / "opencode")
    fetch("https://github.com/astral-sh/uv/releases/download/0.11.7/uv-x86_64-unknown-linux-gnu.tar.gz",
          tmp / "uv.tgz", "sha256", "6681d691eb7f9c00ac6a3af54252f7ab29ae72f0c8f95bdc7f9d1401c23ea868")
    with tarfile.open(tmp / "uv.tgz") as archive:
        with archive.extractfile("uv-x86_64-unknown-linux-gnu/uv") as src:
            extract(src, out / "uv")
    fetch("https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/resolve/"
          "f74adce6aa16316c625447af059dbebe4983757c/qwen2.5-coder-3b-instruct-q4_k_m.gguf?download=true",
          model, "sha256", "724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7")
print("Verified Qwen weights, llama.cpp b7012, OpenCode 1.19.6 and uv 0.11.7.")
