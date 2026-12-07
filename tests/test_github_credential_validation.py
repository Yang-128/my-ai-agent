import unittest
from unittest.mock import patch

from fastapi import HTTPException

from coding_routes import GitHubConnectRequest, github_connection_create


class GitHubCredentialValidationTests(unittest.TestCase):
    def test_invalid_token_is_not_echoed_by_connect_endpoint(self):
        submitted = "recognizable-invalid-github-token"
        body = GitHubConnectRequest(token=submitted)
        with patch("coding_routes.local_request"), patch("coding_routes.connect_github") as connect:
            with self.assertRaises(HTTPException) as caught:
                github_connection_create(object(), body)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertNotIn(submitted, str(caught.exception.detail))
        self.assertNotIn(submitted, repr(body))
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
