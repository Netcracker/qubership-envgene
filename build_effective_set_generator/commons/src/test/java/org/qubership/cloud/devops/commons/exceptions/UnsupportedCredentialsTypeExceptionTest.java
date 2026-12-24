package org.qubership.cloud.devops.commons.exceptions;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class UnsupportedCredentialsTypeExceptionTest {

    @Test
    void parentKeysBuildTheKeyPathOfTheFailedParameter() {
        UnsupportedCredentialsTypeException error =
                new UnsupportedCredentialsTypeException("Credential db has type external")
                        .withParentKey("INNER")
                        .withParentKey("OUTER");

        assertEquals("Failed to resolve parameter OUTER.INNER: Credential db has type external", error.getMessage());
    }
}
