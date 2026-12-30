#!/bin/bash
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

# Builds and tests the fbthrift wheel for PyPI, in containers. The GitHub
# workflow runs this script, and it also runs on other Linux machines:
#
#   VERSION=2026.12.14 ENGINE=podman .github/pypi/build.sh
#
# Steps, the first three by default: image, wheel, test, testpypi. Only image and
# testpypi use the network. The wheel goes to dist/.
set -euo pipefail

cd "$(dirname "$0")/../.."
read -ra ENGINE <<< "${ENGINE:-docker}"
IMAGE=${IMAGE:-fbthrift-wheel}
# A plain Debian with Python, so a library that the wheel lacks is not found.
TEST_IMAGE=${TEST_IMAGE:-docker.io/library/python:3.12-slim}
# More options for the container that compiles, such as limits on its memory.
read -ra LIMITS <<< "${LIMITS:-}"

image() {
  "${ENGINE[@]}" build --network=host -f .github/pypi/Containerfile -t "$IMAGE" .
  "${ENGINE[@]}" pull "$TEST_IMAGE"
}

wheel() {
  rm -rf dist && mkdir dist
  "${ENGINE[@]}" run --rm --network=none "${LIMITS[@]}" \
    -e VERSION="${VERSION:?the version to build}" -e JOBS="${JOBS:-}" \
    -v "$PWD/dist:/dist" "$IMAGE"
}

test_wheel() {
  "${ENGINE[@]}" run --rm --network=none \
    -e VERSION="${VERSION:?the version to test}" \
    -v "$PWD/dist:/dist:ro" -v "$PWD/.github/pypi:/pypi:ro" "$TEST_IMAGE" \
    sh -c 'pip install --no-index --no-deps --find-links /dist "fbthrift==$VERSION" \
      && python /pypi/verify.py'
}

# Tests the wheel that people get from TestPyPI, after its upload.
testpypi() {
  "${ENGINE[@]}" run --rm --network=host \
    -e VERSION="${VERSION:?the version to test}" \
    -v "$PWD:/src:ro" "$TEST_IMAGE" bash /src/.github/pypi/from_testpypi.sh
}

steps=("$@")
[[ ${#steps[@]} -gt 0 ]] || steps=(image wheel test)
for step in "${steps[@]}"; do
  case $step in
    image | wheel | testpypi) "$step" ;;
    test) test_wheel ;;
    *) echo "unknown step: $step" >&2; exit 2 ;;
  esac
done
