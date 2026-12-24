package com.shop.auth;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.shop.model.UserAccount;
import org.junit.jupiter.api.Test;

public class AuthServiceTest {
    @Test
    public void authenticatesAndRevokesToken() {
        AuthService authService = new AuthService(new JwtTokenProvider());
        UserAccount user = new UserAccount("u42", "dev@example.com", "ADMIN", true);
        String token = authService.authenticate(user, "secret");
        assertNotNull(token);
        assertTrue(authService.verifyToken(token));
        authService.revokeToken(token);
        assertFalse(authService.verifyToken(token));
    }
}

