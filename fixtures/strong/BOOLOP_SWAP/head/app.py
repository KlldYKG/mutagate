def can_checkout(has_ticket, is_member):
    allowed = has_ticket and is_member
    return allowed
