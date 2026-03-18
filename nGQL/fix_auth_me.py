import re
with open("app/api/auth.py", "r") as f:
    content = f.read()

replacement = """@router.get("/me")
async def me(principal: Principal = Depends(get_current_principal)) -> dict[str, Any]:
    data = principal.model_dump()
    data["id"] = data["userId"]
    return {"user": data}"""

content = re.sub(
    r"@router.get\(\"/me\"\)\s*async def me\(principal: Principal = Depends\(get_current_principal\)\) -> dict\[str, CurrentUser\]:\s*return \{\"user\": CurrentUser\(\*\*principal\.model_dump\(\)\)\}",
    replacement,
    content
)

with open("app/api/auth.py", "w") as f:
    f.write(content)
print("Done")
