"""Send one prompt to Ollama. See the README for setup."""

from bedrock_core import App
from bedrock_core.providers.ollama import OllamaProvider

agent = App().agent(provider=OllamaProvider(model="llama3.2"))
print(agent.ask("What is a solar eclipse?").output)
