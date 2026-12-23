import os

# Set testing environment variable so camera doesn't monopolize hardware/background threads during tests
os.environ["TESTING"] = "1"
