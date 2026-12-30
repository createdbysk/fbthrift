/*
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package "example.com/demo"

// The compiler holds the annotation files, so this needs no other download.
include "thrift/annotation/python.thrift"

namespace py3 demo

enum Color {
  UNPAINTED = 0,
  RED = 1,
  BLUE = 2,
}

struct Item {
  @python.Name{name = "label"}
  1: string name;
  2: Color color;
  3: list<i32> sizes;
}

service Shop {
  Item paint(1: Item item, 2: Color color);
}
