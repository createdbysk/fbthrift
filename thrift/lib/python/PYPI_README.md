# fbthrift

Thrift is a serialization and RPC framework for communication between services.
You describe your data and services in a `.thrift` file, and the compiler
generates the code.

fbthrift is Meta's fork of Thrift. It is not a distribution of
[Apache Thrift](https://thrift.apache.org/). Meta released it as open source in
February 2014. It closely tracked Apache Thrift at first and has since evolved in
new directions.

This package has the Thrift compiler and the Python runtime from
[fbthrift](https://github.com/meta/fbthrift). The compiler turns `.thrift` files
into Python. The runtime gives that code serialization and an asyncio client and
server.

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

- fbthrift and Apache Thrift do not work side by side in one environment.
- This wheel runs on Linux x86-64.
- APIs can change in any release. Pin a version, and generate your code again
  after each upgrade.

License: Apache 2.0
