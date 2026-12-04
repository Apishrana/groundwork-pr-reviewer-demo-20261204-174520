def is_token_valid(token):
    if token is None:
        return False
    if token.expired:
        return False
    return True
