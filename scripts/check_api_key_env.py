"""Is ANTHROPIC_API_KEY set as a USER environment variable? Prints only presence, prefix and length."""
import winreg

try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        v, _ = winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")
    v = str(v).strip()
    print("user env ANTHROPIC_API_KEY: set, starts with", v[:7] + "...", "length", len(v),
          "| looks like an API key:", v.startswith("sk-ant-"), "| has spaces/quotes:", any(c in v for c in ' "\''))
except FileNotFoundError:
    print("user env ANTHROPIC_API_KEY: NOT set")
