def singleton(cls):
    base_meta = type(cls)

    class SingletonMeta(base_meta):
        _instances = {}

        def __call__(self, *args, **kwargs):
            if self not in self._instances:
                self._instances[self] = super().__call__(*args, **kwargs)
            return self._instances[self]

    new_cls = SingletonMeta(cls.__name__, cls.__bases__, dict(cls.__dict__))
    new_cls.__module__ = cls.__module__
    new_cls.__qualname__ = cls.__qualname__
    return new_cls
