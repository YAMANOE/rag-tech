with open("app/auth/schemas.py", "r") as f:
    text = f.read()

text = text.replace("    userId: str\n", "    userId: str\n    id: str = \"\"\n")

with open("app/auth/schemas.py", "w") as f:
    f.write(text)
print("Done")
