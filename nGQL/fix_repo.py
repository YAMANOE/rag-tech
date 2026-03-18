import re
with open("app/db/repository.py", "r") as f:
    content = f.read()

replacement = """import uuid

async def assert_session_owner(session: AsyncSession, session_id: str, user_id: str) -> bool:
    try:
        uuid.UUID(session_id)
        uuid.UUID(user_id)
    except ValueError:
        return False
    result = await session.execute("""

content = re.sub(
    r"async def assert_session_owner\(session: AsyncSession, session_id: str, user_id: str\) -> bool:\s+result = await session\.execute\(",
    replacement,
    content
)

with open("app/db/repository.py", "w") as f:
    f.write(content)
print("Done")
