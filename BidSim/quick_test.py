class Foo:
    def __init__(self):
        self.my_dict = {}

    def add_to_dict(self, key, value):
        if key not in self.my_dict:
            self.my_dict[key] = []
        self.my_dict[key].append(value)

class Bar:
    def __init__(self, some_dict):
        self.some_dict = some_dict

    def get_values(self, key):
        return self.some_dict.get(key, [])

foo_instance = Foo()
foo_instance.add_to_dict("a", 1)
bar_instance = Bar(foo_instance.my_dict)
foo_instance.add_to_dict("a", 2)
print(bar_instance.get_values("a"))
