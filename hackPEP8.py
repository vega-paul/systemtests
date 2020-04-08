import sys


class context:
    def __enter__(self):
        sys.path.append("generated")

    def __exit__(self, *args):
        pass


