from urllib.parse import quote


def encode_uri_component(string: str):
    return quote(string, safe="-_.!~*'()")
