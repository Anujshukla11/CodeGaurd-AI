package com.shop.auth;

import com.shop.model.UserAccount;

/** Minimal JWT-style token provider for demonstration purposes (non-cryptographic). */
public class JwtTokenProvider implements TokenProvider {
    private static final String PREFIX = "jwt_";

    @Override
    public String issueToken(UserAccount account) {
        if (account == null || !account.active()) {
            throw new IllegalArgumentException("Inactive or null account");
        }
        return PREFIX + account.userId();
    }

    @Override
    public boolean validateToken(String token) {
        return token != null && token.startsWith(PREFIX) && token.length() > PREFIX.length();
    }

    @Override
    public String extractUserId(String token) {
        if (!validateToken(token)) {
            return null;
        }
        return token.substring(PREFIX.length());
    }
}

