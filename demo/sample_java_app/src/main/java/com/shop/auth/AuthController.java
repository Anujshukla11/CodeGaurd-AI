package com.shop.auth;

import com.shop.model.UserAccount;

/** Entry-point controller handling login, logout, and session validation requests. */
public class AuthController {
    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    public String login(UserAccount account, String password) {
        return this.authService.authenticate(account, password);
    }

    public boolean checkSession(String token) {
        return this.authService.verifyToken(token);
    }

    public String currentUser(String token) {
        return this.authService.resolveUserId(token);
    }

    public void logout(String token) {
        this.authService.revokeToken(token);
    }
}

