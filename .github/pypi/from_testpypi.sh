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

# Installs fbthrift $VERSION from TestPyPI, and tests it as a user would. build.sh
# runs this in a clean container.
set -euo pipefail

repository=$(cd "$(dirname "$0")/../.." && pwd)

# Anyone can upload to TestPyPI, so take nothing else from it. fbthrift needs no
# other package.
install() {
  pip install --no-cache-dir --no-deps --index-url https://test.pypi.org/simple/ \
    "fbthrift==$VERSION"
}

# A new version can take a few minutes to appear.
tries=1
until install; do
  if [[ $tries -ge ${TRIES:-20} ]]; then
    echo "TestPyPI does not offer fbthrift $VERSION" >&2
    exit 1
  fi
  tries=$((tries + 1))
  sleep "${WAIT_SECONDS:-30}"
done

python "$repository/.github/pypi/verify.py"

# The echo example, which also needs click, from PyPI.
pip install --no-cache-dir click
example=$(mktemp -d)
cp -r "$repository/thrift/example/." "$example"
cd "$example"
thrift --gen mstch_python -out . if/chatroom.thrift

python -u -m python.server.echo_server > server.log 2>&1 &
server=$!
trap 'kill "$server"' EXIT
for _ in $(seq 60); do
  if grep -q Listening server.log; then break; fi
  sleep 1
done

# The client stops with an error when its input ends, so judge it by its answer.
answer=$(echo hello | python -m python.client.echo_client 2> client.log) || true
if [[ $answer != *"< hello"* ]]; then
  cat server.log client.log >&2
  echo "ECHO EXAMPLE: FAIL, no '< hello' in the client's output: $answer" >&2
  exit 1
fi
echo "ECHO EXAMPLE: PASS"
