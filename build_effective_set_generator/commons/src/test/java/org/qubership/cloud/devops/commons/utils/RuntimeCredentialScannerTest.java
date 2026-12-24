package org.qubership.cloud.devops.commons.utils;

import org.junit.jupiter.api.Test;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

class RuntimeCredentialScannerTest {

    private static Parameter plain(Object value) {
        return Parameter.builder().value(value).secured(false).build();
    }

    private static Parameter secret(Object value) {
        return Parameter.builder().value(value).secured(true).build();
    }

    private static Map<String, Parameter> params(Object... keysAndValues) {
        Map<String, Parameter> result = new LinkedHashMap<>();
        for (int i = 0; i < keysAndValues.length; i += 2) {
            result.put((String) keysAndValues[i], (Parameter) keysAndValues[i + 1]);
        }
        return result;
    }

    @Test
    void resolvedPlainValuesHaveNoCredentials() {
        assertEquals(List.of(), RuntimeCredentialScanner.findInResolved(
                params("URL", plain("http://host"), "NESTED", plain(params("A", plain("b"))))));
    }

    @Test
    void resolvedSecuredValueIsReportedByKeyPath() {
        List<String> keys = RuntimeCredentialScanner.findInResolved(params(
                "TOP", secret("s3cr3t"),
                "NESTED", plain(params("INNER", secret("s3cr3t"))),
                "LIST", plain(List.of(plain("ok"), secret("s3cr3t")))));

        assertEquals(List.of("TOP", "NESTED.INNER", "LIST[1]"), keys);
        assertFalse(String.join(",", keys).contains("s3cr3t"));
    }

    private static Parameter secretFrom(String origin) {
        return Parameter.builder().origin(origin).value("s3cr3t").secured(true).build();
    }

    @Test
    void resolvedKeyNamesWhereItsTopLevelParameterIsDefined() {
        Parameter nested = Parameter.builder().origin("Env/Namespace/App/config-server: t/c/ns/app")
                .value(params("INNER", secret("s3cr3t"))).build();

        assertEquals(List.of("NESTED.INNER, from the Application", "SET, from ParameterSet db-params",
                        "CLOUD_APP, from the Cloud for application app", "CUSTOM", "BLANK"),
                RuntimeCredentialScanner.findInResolved(params(
                        "NESTED", nested,
                        "SET", secretFrom("Params/Cloud/Apps: t/c/db-params/app"),
                        "CLOUD_APP", secretFrom("Env/Cloud/App/config-server: t/c/app"),
                        "CUSTOM", secretFrom("Custom"),
                        "BLANK", secretFrom(""))));
    }

    @Test
    void keysAreListedOnePerLine() {
        assertEquals("  - A, from the Application" + System.lineSeparator() + "  - B",
                RuntimeCredentialScanner.asList(List.of("A, from the Application", "B")));
    }

    @Test
    void resolvedCredentialReferenceIsReported() {
        Map<String, Parameter> ref = params("$type", plain("credRef"), "credId", plain("db-cred"));

        assertEquals(List.of("REF"), RuntimeCredentialScanner.findInResolved(params("REF", plain(ref))));
    }

    @Test
    void rawCredsGetAndCredentialReferenceAreReported() {
        Map<String, Object> raw = new LinkedHashMap<>();
        raw.put("MACRO", "${creds.get('db-cred').password}");
        raw.put("PLAIN", "value");
        raw.put("NESTED", Map.of("REF", Map.of("$type", "credRef", "credId", "db-cred")));
        raw.put("LIST", List.of("ok", "x-${creds.get(\"db-cred\").username}"));

        assertEquals(List.of("runtime.MACRO", "runtime.NESTED.REF", "runtime.LIST[1]"),
                RuntimeCredentialScanner.findInRaw("runtime", raw));
    }

    @Test
    void rawPlainTextSecretIsNotDetected() {
        assertEquals(List.of(), RuntimeCredentialScanner.findInRaw("runtime", Map.of("PASSWORD", "hunter2")));
    }
}
