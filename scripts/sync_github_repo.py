# 按 owner 和 repo 检查 GitHub 仓库访问权限，输出全名和默认分支。
import argparse
import asyncio

from app.services.github.client import GitHubClient


async def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-test GitHub repository access.")
    parser.add_argument("owner")
    parser.add_argument("repo")
    args = parser.parse_args()
    data = await GitHubClient().get_repo(args.owner, args.repo)
    print({"full_name": data.get("full_name"), "default_branch": data.get("default_branch")})


if __name__ == "__main__":
    asyncio.run(main())
