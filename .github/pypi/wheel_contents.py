# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Check which third-party code the fbthrift wheel holds, and add its licenses.

Usage: wheel_contents.py <wheel> <output folder>

Runs in the build container, after the build. It fails when the wheel, or the
source that went into it, has third-party code or a version that this file does
not list, or when a license is missing. An update to a library therefore changes
this file on purpose.
"""

import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from elftools.elf.elffile import ELFFile

REPOS = "/scratch/repos/github.com-"
EXTRACTED = "/scratch/extracted/"
FOLLY = f"{REPOS}facebook-folly.git/"
LIBEVENT = f"{EXTRACTED}libevent-python-*/libevent-*/"
LIBOQS = f"{EXTRACTED}liboqs-*/liboqs-*/"
MVFST = f"{REPOS}facebook-mvfst.git/"
# Texts for code that arrives without its own license file.
TEXTS = f"{Path(__file__).resolve().parent}/licenses/"

# The shared libraries in the wheel, by file name without auditwheel's hash, and
# the license of each.
BUNDLED = {
    "libcrypto.so.3": "openssl",
    "libfizz.so.1.0.0": "fizz",
    "libfmt.so.12.1.0": "fmt",
    "libfolly.so.0.58.0-dev": "folly",
    "libfolly_python_cpp.so.0.58.0-dev": "folly",
    "libgflags.so.2.3.0": "gflags",
    "libglog.so.0.7.0": "glog",
    "liblz4.so.1.8.3": "lz4",
    "liblzma.so.5.8.5": "xz",
    "libsnappy.so.1.1.8": "snappy",
    "libsodium.so.23.3.0": "libsodium",
    "libssl.so.3": "openssl",
    "libthrift_python_cpp.so.1.0.0": "fbthrift",
    "libunwind.so.8.0.1": "libunwind",
    "libwangle.so.1.0.0": "wangle",
    "libxxhash.so.0.8.2": "xxhash",
    "libzstd.so.1.6.0": "zstd",
}

# The programs in the wheel, and the license of each.
PROGRAMS = {"thrift": "fbthrift"}

# The Linux packages that some of those libraries come from. A release number can carry a
# security fix that the library's own version does not show.
PACKAGES = {
    "libsodium-1.0.18-9.el8",
    "libunwind-1.3.1-3.el8",
    "lz4-libs-1.8.3-5.el8_10",
    "snappy-1.1.8-3.el8",
    "xxhash-libs-0.8.2-1.el8",
}

# Text that a file must hold, for a version that the file's name does not show.
REQUIRED_TEXT = {"libcrypto.so.3": b"OpenSSL 3.5.10 "}

# Text that no file may hold, because it shows that a library is compiled in.
FORBIDDEN_TEXT = {"libiberty": b"cplus_demangle_fill_name", "libdwarf": b"libdwarf"}

# The dependencies that the build tool compiled, and the license of each.
DEPENDENCIES = {
    "fast_float": "fast_float",
    "fbthrift-python": "fbthrift",
    "fizz-python": "fizz",
    "fmt-python": "fmt",
    "folly-python": "folly",
    "gflags": "gflags",
    "glog": "glog",
    "libevent-python": "libevent",
    "liboqs": "liboqs",
    "mvfst-python": "mvfst",
    "wangle-python": "wangle",
}

# Our own projects copy other people's code into folders with these names.
THIRD_PARTY_FOLDERS = {"external", "third-party", "third_party"}
NOT_CODE = {".clang-format", "BUCK", "CMakeLists.txt"}
PROJECTS = [
    FOLLY,
    MVFST,
    f"{REPOS}facebook-wangle.git/",
    f"{REPOS}facebookincubator-fizz.git/",
    "/src/fbthrift/",
]

# What those folders hold, and the license of each.
THIRD_PARTY = {
    "folly/external/boost-fcontext": "boost-fcontext",
    "folly/external/farmhash": "farmhash",
    "folly/external/fast-crc32": "fast-crc32",
    "folly/external/nvidia": "nvidia",
    "folly/external/rapidhash": "rapidhash",
    "quic/common/third-party/LICENSE.md": "better-enums",
    "quic/common/third-party/enum.h": "better-enums",
    "quic/common/third-party/expected.hpp": "expected-lite",
    "quic/common/third-party/optional.h": "tiny-optional",
    "quic/common/third-party/optional_flag_manipulator_fwd.h": "tiny-optional",
    "quic/congestion_control/third_party/LICENSE": "chromium",
    "quic/congestion_control/third_party/windowed_filter.h": "chromium",
    "quic/server/third-party/siphash.h": "siphash",
}

NOT_IN_WHEEL = {
    # Only the tests use it.
    "googletest",
    # Arm code, and the wheel is for x86-64.
    "folly/external/aor",
}

# Where to find each license. Every pattern must match one file. setup.py adds
# fbthrift's own.
LICENSES = {
    "better-enums": [f"{MVFST}quic/common/third-party/LICENSE.md"],
    "boost": ["/usr/share/licenses/boost169/LICENSE_1_0.txt"],
    "boost-fcontext": [f"{FOLLY}folly/external/boost-fcontext/LICENSE_1_0.txt"],
    "chromium": [f"{MVFST}quic/congestion_control/third_party/LICENSE"],
    # folly/hash/Hash.h has one function from it.
    "cityhash": [f"{TEXTS}cityhash.txt"],
    # liboqs has one file from it, which only links to its license.
    "cryptogams": [f"{TEXTS}cryptogams.txt"],
    "fast-crc32": [f"{TEXTS}fast-crc32.txt"],
    "fast_float": [f"{EXTRACTED}fast_float-*/fast_float-*/LICENSE-MIT"],
    "fizz": [f"{REPOS}facebookincubator-fizz.git/LICENSE"],
    "fmt": [f"{EXTRACTED}fmt-python-*/fmt-*/LICENSE"],
    "folly": [f"{FOLLY}LICENSE"],
    "gflags": [f"{EXTRACTED}gflags-*/gflags-*/COPYING.txt"],
    "glog": [f"{REPOS}google-glog.git/COPYING"],
    "libatomic": [
        "/usr/share/licenses/libgcc/COPYING.RUNTIME",
        "/usr/share/licenses/libgcc/COPYING3",
    ],
    "libevent": [f"{LIBEVENT}LICENSE"],
    "liboqs": [f"{LIBOQS}LICENSE.txt"],
    "liboqs-kyber": [f"{LIBOQS}src/kem/kyber/pqcrystals-kyber_kyber768_ref/LICENSE"],
    "liboqs-ml-kem": [
        f"{LIBOQS}src/kem/ml_kem/pqcrystals-kyber-standard_ml-kem-768_ref/LICENSE"
    ],
    "libsodium": ["/usr/share/licenses/libsodium/LICENSE"],
    "libunwind": ["/usr/share/licenses/libunwind/COPYING"],
    "lz4": ["/usr/share/doc/lz4-libs/LICENSE"],
    "mvfst": [f"{MVFST}LICENSE"],
    "openssl": ["/src/third_party/openssl-3.5.10/LICENSE.txt"],
    "snappy": ["/usr/share/doc/snappy/COPYING"],
    "wangle": [f"{REPOS}facebook-wangle.git/LICENSE"],
    "xxhash": ["/usr/share/licenses/xxhash-libs/LICENSE"],
    "xz": [
        "/src/third_party/xz-5.8.5/COPYING",
        "/src/third_party/xz-5.8.5/COPYING.0BSD",
    ],
    "zstd": ["/src/third_party/zstd-1.6.0/LICENSE"],
}

# Source files that carry their own license in the comment at the top.
NOTICES = {
    "chromium": [f"{MVFST}quic/congestion_control/third_party/windowed_filter.h"],
    "crc32c": [f"{FOLLY}folly/hash/detail/Crc32cDetail.cpp"],
    "crc32c-combine": [f"{FOLLY}folly/hash/detail/ChecksumDetail.cpp"],
    # Its license is Boost's, which is in LICENSES.
    "expected-lite": [f"{MVFST}quic/common/third-party/expected.hpp"],
    "farmhash": [f"{FOLLY}folly/external/farmhash/farmhash.cpp"],
    "libevent": [f"{LIBEVENT}compat/sys/queue.h"],
    "liboqs": [
        f"{LIBOQS}src/common/aes/aes_c.c",
        f"{LIBOQS}src/common/rand/rand_nist.c",
        f"{LIBOQS}src/common/sha3/xkcp_low/KeccakP-1600/avx2/KeccakP-1600-AVX2.S",
        f"{LIBOQS}src/common/sha3/xkcp_low/KeccakP-1600/plain-64bits/brg_endian.h",
    ],
    # Its license is Apache 2.0, as folly's is.
    "nvidia": [f"{FOLLY}folly/external/nvidia/detail/RangeSve2.cpp"],
    "rapidhash": [f"{FOLLY}folly/external/rapidhash/rapidhash.h"],
    "siphash": [f"{MVFST}quic/server/third-party/siphash.h"],
    "tiny-optional": [f"{MVFST}quic/common/third-party/optional.h"],
}


@dataclass(frozen=True)
class BuildFacts:
    """What went into the wheel, as the machine that built it reports."""

    # Linux packages, as name-version-release.
    packages: frozenset[str]
    # The build tool's names for what it compiled.
    dependencies: frozenset[str]
    # Paths inside our own projects.
    third_party: frozenset[str]


def third_party_paths(projects: Iterable[str]) -> frozenset[str]:
    found = set()
    for project in map(Path, projects):
        for folder, subfolders, files in project.walk():
            if folder.name in THIRD_PARTY_FOLDERS:
                names = {*subfolders, *files} - NOT_CODE
                found |= {str((folder / n).relative_to(project)) for n in names}
                subfolders.clear()
            elif ".git" in subfolders:
                subfolders.remove(".git")
    return frozenset(found)


def read_build_facts() -> BuildFacts:
    names = [p.rsplit("-", 2)[0] for p in sorted(PACKAGES)]
    query = ["rpm", "-q", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}\n", *names]
    # The build tool ends the folder names of the dependencies that it downloads
    # with a hash of 43 characters.
    folders = Path("/scratch/installed").iterdir()
    return BuildFacts(
        packages=frozenset(subprocess.check_output(query, text=True).split()),
        dependencies=frozenset(re.sub(r"-[\w-]{43}$", "", p.name) for p in folders),
        third_party=third_party_paths(PROJECTS),
    )


def only_match(pattern: str) -> Path:
    found = list(Path("/").glob(pattern.lstrip("/")))
    if len(found) != 1:
        raise SystemExit(f"expected one file for {pattern}, found {len(found)}")
    return found[0]


def top_comment(source: str) -> str:
    """The comments before the first line of code."""
    kept = []
    in_block = False
    for line in source.splitlines():
        text = line.strip()
        if text == "#pragma once":
            continue
        starts_block = text.startswith("/*")
        if text and not (in_block or starts_block or text.startswith(("//", "#"))):
            break
        if text.startswith(("#include", "#if", "#define", "#pragma")):
            break
        kept.append(line)
        in_block = (in_block or starts_block) and "*/" not in text
    comment = "\n".join(kept).strip()
    if "opyright" not in comment:
        raise SystemExit("a source file no longer starts with its license")
    return comment + "\n"


def read_license_texts() -> dict[str, str]:
    """Each license text, by its path in the wheel's licenses folder."""
    texts = {}
    for name, patterns in LICENSES.items():
        for path in map(only_match, patterns):
            texts[f"third_party/{name}/{path.name}"] = path.read_text(errors="replace")
    for name, patterns in NOTICES.items():
        for path in map(only_match, patterns):
            notice = top_comment(path.read_text(errors="replace"))
            texts[f"third_party/{name}/{path.name}.txt"] = notice
    return texts


def has_debug_info(library: Path) -> bool:
    with library.open("rb") as file:
        return ELFFile(file).get_section_by_name(".debug_info") is not None


def problems(root: Path, facts: BuildFacts) -> list[str]:
    libraries = {
        re.sub(r"-[0-9a-f]{8}(?=\.so)", "", path.name): path
        for path in (root / "fbthrift.libs").iterdir()
    }
    programs = {path.name: path for path in (root / "fbthrift.scripts").glob("*")}
    unlisted = {
        "program": programs.keys() - PROGRAMS.keys(),
        "library": libraries.keys() - BUNDLED.keys(),
        "package": facts.packages - PACKAGES,
        "dependency": facts.dependencies - DEPENDENCIES.keys() - NOT_IN_WHEEL,
        "third-party code": facts.third_party - THIRD_PARTY.keys() - NOT_IN_WHEEL,
    }
    found = [
        f"unexpected {kind} {n}" for kind, ns in unlisted.items() for n in sorted(ns)
    ]
    found += [f"missing library {n}" for n in sorted(BUNDLED.keys() - libraries.keys())]
    found += [f"missing program {n}" for n in sorted(PROGRAMS.keys() - programs.keys())]
    needed = {
        *BUNDLED.values(),
        *PROGRAMS.values(),
        *DEPENDENCIES.values(),
        *THIRD_PARTY.values(),
    }
    unlicensed = needed - LICENSES.keys() - NOTICES.keys() - {"fbthrift"}
    found += [f"no license listed for {n}" for n in sorted(unlicensed)]
    for name, text in REQUIRED_TEXT.items():
        if name in libraries and text not in libraries[name].read_bytes():
            found.append(f"{name} does not hold {text!r}")
    for path in sorted([*root.rglob("*.so*"), *programs.values()]):
        data = path.read_bytes()
        found += [
            f"{path.name} holds {n}" for n, t in FORBIDDEN_TEXT.items() if t in data
        ]
        if has_debug_info(path):
            found.append(f"{path.name} holds debug symbols")
    return found


def add_licenses(root: Path, texts: dict[str, str]) -> None:
    (info,) = root.glob("*.dist-info")
    for name, text in texts.items():
        target = info / "licenses" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    metadata = info / "METADATA"
    head, blank, body = metadata.read_text().partition("\n\n")
    head += "".join(f"\nLicense-File: {name}" for name in sorted(texts))
    metadata.write_text(head + blank + body)


def main() -> None:
    wheel, output = sys.argv[1:]
    facts = read_build_facts()
    texts = read_license_texts()
    with tempfile.TemporaryDirectory() as folder:
        run = [sys.executable, "-m", "wheel"]
        subprocess.check_call([*run, "unpack", "--dest", folder, wheel])
        (root,) = Path(folder).iterdir()
        if found := problems(root, facts):
            raise SystemExit("\n".join(found))
        add_licenses(root, texts)
        print(f"added {len(texts)} license files")
        subprocess.check_call([*run, "pack", "--dest-dir", output, str(root)])


if __name__ == "__main__":
    main()
