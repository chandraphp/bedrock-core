"""Send one prompt to Anthropic. See the README for setup."""

from bedrock_core import App
from bedrock_core.providers.anthropic import AnthropicProvider

agent = App().agent(provider=AnthropicProvider())
print(agent.ask("What is a solar eclipse?").output)
