"""kpin - KeePass (KDBX)-backed secret injector for dev projects."""

from .cli import main

__all__ = ["main"]

if __name__ == "__main__":
    main()
