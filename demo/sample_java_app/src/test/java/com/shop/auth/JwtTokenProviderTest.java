package com.shop.auth;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.shop.model.UserAccount;
import org.junit.jupiter.api.Test;

public class JwtTokenProviderTest {
    @Test
    public void issuesAndValidatesToken() {
        JwtTokenProvider provider = new JwtTokenProvider();
        UserAccount user = new UserAccount("u1", "u1@example.com", "USER", true);
        String token = provider.issueToken(user);
        assertTrue(provider.validateToken(token));
        assertEquals("u1", provider.extractUserId(token));
    }

    @Test
    public void rejectsInvalidToken() {
        JwtTokenProvider provider = new JwtTokenProvider();
        assertFalse(provider.validateToken("bad_token"));
        assertNull(provider.extractUserId("bad_token"));
    }
}

