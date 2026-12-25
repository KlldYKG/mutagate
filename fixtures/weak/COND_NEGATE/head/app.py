def can_publish(is_verified):
    allowed = False
    if is_verified:
        allowed = True
    return allowed
