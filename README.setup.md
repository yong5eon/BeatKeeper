# BeatKeeper

BeatKeeper is a Python worker that runs scheduled tasks according to the machine's local time.

## Requirements and installation

Python 3.10 or later is required. Install the package with:

```shell
python -m pip install BeatKeeper
```

## Minimal example

Save this as `hello.py`:

```python
from BeatKeeper import Properties, Task, ThreadPool, Worker


class SayHello(Task, properties=Properties(minute="*")):
  def run(self) -> None:
    print("Hello from BeatKeeper", flush=True)


if __name__ == "__main__":
  worker = Worker(ThreadPool(max=1))
  worker.register(SayHello)
  worker.run()
```

Run `python hello.py` in the same environment where BeatKeeper is installed. Starting with the next minute boundary, the program prints:

```text
Hello from BeatKeeper
```

It prints again each minute until you press `Ctrl+C`.
