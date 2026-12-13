from hypothesis import settings

settings.register_profile("fast", max_examples=25, database=None, derandomize=False)
