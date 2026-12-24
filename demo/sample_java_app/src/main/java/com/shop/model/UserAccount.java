package com.shop.model;

/** Immutable representation of an authenticated user account. */
public record UserAccount(String userId, String email, String role, boolean active) {
    public boolean isAdmin() {
        return active && "ADMIN".equalsIgnoreCase(role);
    }
}

