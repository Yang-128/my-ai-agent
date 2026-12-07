"""Offline tests for the trusted GitHub coding broker."""
import base64
import unittest
import httpx
import github_coding
from terminal_runner import CodingError


class GitHubBrokerTests(unittest.TestCase):
    def test_client_rejects_arbitrary_urls_and_non_repo_paths(self):
        with github_coding.GitHubAPI("x" * 40) as api:
            for path in ("https://evil.example/repos/a/b", "//evil.example/x", "/user"):
                with self.assertRaises(CodingError):
                    api.request("GET", path)

    def test_client_does_not_follow_redirects(self):
        def handler(request):
            return httpx.Response(302, headers={"Location": "https://evil.example/steal"})
        with github_coding.GitHubAPI("x" * 40, transport=httpx.MockTransport(handler)) as api:
            with self.assertRaises(CodingError):
                api.request("GET", "/repos/Yang-128/my-ai-agent")

    def test_remote_source_pins_commit_and_filters_unsafe_paths(self):
        content = "print('ok')\n"
        encoded = base64.b64encode(content.encode()).decode()
        def handler(request):
            path = request.url.path
            if path.endswith("/repos/Yang-128/my-ai-agent"):
                return httpx.Response(200, json={"full_name": github_coding.REPOSITORY, "default_branch": "main"})
            if path.endswith("/git/ref/heads/main"):
                return httpx.Response(200, json={"object": {"sha": "a" * 40}})
            if path.endswith("/git/commits/" + "a" * 40):
                return httpx.Response(200, json={"sha": "a" * 40, "tree": {"sha": "b" * 40}})
            if path.endswith("/git/trees/" + "b" * 40):
                return httpx.Response(200, json={"truncated": False, "tree": [
                    {"path": "app.py", "mode": "100644", "type": "blob", "sha": "c" * 40, "size": len(content)},
                    {"path": "chat.py", "mode": "100644", "type": "blob", "sha": "d" * 40, "size": len(content)},
                    {"path": "scripts/check.py", "mode": "100644", "type": "blob", "sha": "e" * 40, "size": len(content)},
                    {"path": ".env", "mode": "100644", "type": "blob", "sha": "f" * 40, "size": 6},
                ]})
            if path.endswith("/git/blobs/" + "c" * 40) or path.endswith("/git/blobs/" + "d" * 40) or path.endswith("/git/blobs/" + "e" * 40):
                return httpx.Response(200, json={"encoding": "base64", "content": encoded})
            return httpx.Response(404, json={"message": "not found"})
        with github_coding.GitHubAPI("x" * 40, transport=httpx.MockTransport(handler)) as api:
            revision, files = github_coding.remote_source(api=api)
        self.assertEqual(revision, "a" * 40)
        self.assertEqual(set(files), {"app.py", "chat.py", "scripts/check.py"})
        self.assertNotIn(".env", files)


if __name__ == "__main__":
    unittest.main()
