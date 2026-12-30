# fbthrift

The Thrift compiler and Python runtime from
[fbthrift](https://github.com/meta/fbthrift), Meta's branch of Thrift. The
compiler turns `.thrift` files into Python. The runtime gives that code
serialization and an asyncio client and server.

```
pip install fbthrift
```

Describe your data in a file such as `example.thrift`:

```
package "example.com/demo"

namespace py3 demo

struct Item {
  1: string name;
  2: list<i32> sizes;
}
```

Generate Python from it, into the current folder:

```
thrift --gen mstch_python -out . example.thrift
```

Then use it from the same folder:

```python
from demo.example.thrift_types import Item
from thrift.python.serializer import deserialize, serialize

data = serialize(Item(name="bike", sizes=[1, 2]))
print(deserialize(Item, data))
```

## Before you install

- **Do not install it next to Apache Thrift.** Both packages install a module
  named `thrift`, so whichever comes second overwrites part of the other. Use
  separate virtual environments.
- **It is for Linux on x86-64** with glibc 2.28 or later.
- **Generate your code again after an upgrade.** The compiler and the runtime
  are made for each other, so use both from the same release.
- `thrift.python.any` and `thrift.python.schema` are not included yet.

fbthrift is licensed under Apache 2.0. The wheel also bundles other open-source
libraries; their licenses are inside it.
