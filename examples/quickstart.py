"""Ask the default mock provider without credentials or a network connection."""

from bedrock_core import App

response = App().agent().ask("Hello")
assert response.output
print(response.output)
