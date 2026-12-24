package com.shop.auth;

import com.shop.model.UserAccount;

/** Contract for issuing and verifying user session tokens. */
public interface TokenProvider {
    String issueToken(UserAccount account);

    boolean validateToken(String token);

    String extractUserId(String token);
}

