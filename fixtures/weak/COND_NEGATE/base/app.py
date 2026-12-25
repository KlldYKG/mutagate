def can_publish(is_verified):
    allowed = False
    if not is_verified:
        allowed = True
    return allowed
