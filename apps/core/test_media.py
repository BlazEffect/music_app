from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import RequestFactory, SimpleTestCase

from config.media import serve_media


class MediaRangeTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = directory.name
        self.data = bytes(range(256)) * 80
        Path(self.root, "track.mp3").write_bytes(self.data)
        self.factory = RequestFactory()

    def request_media(self, method="get", **headers):
        request = getattr(self.factory, method)("/media/track.mp3", headers=headers)
        response = serve_media(request, "track.mp3", self.root)
        self.addCleanup(response.close)
        return response

    def test_full_response_and_head_advertise_byte_ranges(self):
        response = self.request_media()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(b"".join(response.streaming_content), self.data)
        head = self.request_media(method="head", Range="bytes=0-4")
        self.assertEqual(head.status_code, 200)
        self.assertEqual(head["Content-Length"], str(len(self.data)))

    def test_bounded_open_ended_and_suffix_ranges(self):
        for header, start, end in (
            ("bytes=23-15024", 23, 15024),
            ("bytes=20000-", 20000, 20479),
            ("bytes=-140", 20340, 20479),
        ):
            with self.subTest(header=header):
                response = self.request_media(Range=header)
                self.assertEqual(response.status_code, 206)
                self.assertEqual(response["Content-Range"], f"bytes {start}-{end}/{len(self.data)}")
                self.assertEqual(int(response["Content-Length"]), end - start + 1)
                self.assertEqual(b"".join(response.streaming_content), self.data[start:end + 1])

    def test_range_outside_file(self):
        response = self.request_media(Range="bytes=25000-")
        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], f"bytes */{len(self.data)}")

    def test_stale_if_range_returns_full_file(self):
        response = self.request_media(Range="bytes=0-4", **{"If-Range": '"stale"'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), self.data)
