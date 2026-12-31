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

"""How the fbthrift wheel on PyPI differs from the wheel setup.py builds by default.

THRIFT_PYTHON_PYPI_VERSION in thrift/lib/python/CMakeLists.txt turns this on.
"""

from pathlib import Path
from typing import TypedDict

from setuptools import Command
from setuptools.command.build_py import build_py

# These import generated modules, such as apache.thrift.type, that the CMake
# build does not produce, so nobody could import them.
UNAVAILABLE_PACKAGES = ("thrift.python.any", "thrift.python.schema")
UNAVAILABLE_MODULES = (
    "apache.thrift.metadata.builders",
    "thrift.py3.metadata",
    "thrift.python.conformance.any_registry",
)


def is_available(module: str) -> bool:
    package = module.rpartition(".")[0]
    return module not in UNAVAILABLE_MODULES and package not in UNAVAILABLE_PACKAGES


class BuildAvailablePy(build_py):
    def find_package_modules(
        self, package: str, package_dir: str
    ) -> list[tuple[str, str, str]]:
        return [
            (parent, name, path)
            for parent, name, path in super().find_package_modules(package, package_dir)
            if is_available(f"{parent}.{name}")
        ]


class BuildPrograms(Command):
    """Copies compiled programs. The usual command would read them as text."""

    user_options = []

    def initialize_options(self) -> None:
        self.build_dir = None

    def finalize_options(self) -> None:
        self.set_undefined_options("build", ("build_scripts", "build_dir"))

    def get_source_files(self) -> list[str]:
        # setuptools asks for these. A compiled program is not a source file.
        return []

    def run(self) -> None:
        self.mkpath(self.build_dir)
        for program in self.distribution.scripts:
            self.copy_file(program, str(Path(self.build_dir, Path(program).name)))


class SetupOptions(TypedDict):
    name: str
    version: str
    packages: list[str]
    exclude_package_data: dict[str, list[str]]
    scripts: list[str]
    cmdclass: dict[str, type[Command]]
    description: str
    long_description: str
    long_description_content_type: str
    license: str
    python_requires: str
    url: str
    classifiers: list[str]


def setup_options(
    version: str, packages: list[str], python: str, readme: str, compiler: str
) -> SetupOptions:
    """The setup() arguments that replace the default ones.

    python is the version that builds the wheel, such as 3.12, and compiler is the
    path of the Thrift compiler. CMake puts LICENSE in the working directory.
    """
    return {
        # Apache Thrift owns the name "thrift" on PyPI. The import package is
        # still thrift.
        "name": "fbthrift",
        "version": version,
        "packages": [p for p in packages if p not in UNAVAILABLE_PACKAGES],
        "exclude_package_data": {"thrift.py3": ["metadata.pyi"]},
        "scripts": [compiler],
        "cmdclass": {
            "build_py": BuildAvailablePy,
            "build_scripts": BuildPrograms,
        },
        "description": "Thrift compiler and Python runtime from fbthrift, Meta's fork of Thrift",
        "long_description": readme,
        "long_description_content_type": "text/markdown",
        "license": "Apache-2.0",
        # The extensions use CPython's internal object layout, so a wheel works
        # only with the version that built it.
        "python_requires": f"=={python}.*",
        "url": "https://github.com/meta/fbthrift",
        "classifiers": [
            "Development Status :: 4 - Beta",
            "Intended Audience :: Developers",
            "Operating System :: POSIX :: Linux",
            f"Programming Language :: Python :: {python}",
            "Programming Language :: Python :: Implementation :: CPython",
        ],
    }
