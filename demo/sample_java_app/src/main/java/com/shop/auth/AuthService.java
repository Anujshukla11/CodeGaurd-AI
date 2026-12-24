package com.shop.auth;

import com.shop.model.UserAccount;
import java.util.HashSet;
import java.util.Set;

/** Core authentication and session-revocation service. */
public class AuthService {
    private final TokenProvider tokenProvider;
    private final Set<String> revokedTokens = new HashSet<>();

    public AuthService(TokenProvider tokenProvider) {
        this.tokenProvider = tokenProvider;
    }

    public String authenticate(UserAccount account, String password) {
        if (account == null || !account.active() || password == null || password.isBlank()) {
            return null;
        }
        return this.tokenProvider.issueToken(account);
    }

    public String authenticate(UserAccount account, String password, boolean rememberDevice) {
        String base = authenticate(account, password);
        if (base == null) {
            return null;
        }
        return rememberDevice ? base + "_long" : base;
    }

    public boolean verifyToken(String token) {
        if (token == null || revokedTokens.contains(token)) {
            return false;
        }
        return this.tokenProvider.validateToken(token);
    }

    public String resolveUserId(String token) {
        if (!verifyToken(token)) {
            return null;
        }
        return this.tokenProvider.extractUserId(token);
    }

    public void revokeToken(String token) {
        if (token != null && !token.isBlank()) {
            revokedTokens.add(token);
        }
    }
}

