from hypothesis import settings

settings.register_profile("fast", max_examples=25, database=None, derandomize=False)
settings.register_profile("exercises", max_examples=1_000, database=None)
