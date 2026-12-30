/*
 * Copyright 2024-2025 NetCracker Technology Corporation
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package org.qubership.cloud.devops.cli;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import io.quarkus.picocli.runtime.annotations.TopCommand;
import io.quarkus.test.junit.QuarkusTest;
import jakarta.inject.Inject;
import org.apache.commons.io.FileUtils;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.qubership.cloud.devops.cli.pojo.dto.input.InputData;
import org.qubership.cloud.devops.cli.pojo.dto.shared.SharedData;
import org.qubership.cloud.devops.cli.utils.FileTestUtils;
import picocli.CommandLine;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.logging.Handler;
import java.util.logging.LogRecord;
import java.util.logging.Logger;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@QuarkusTest
public class CmdbCliTest {
    private static final Set<String> SENSITIVE_PARAMETER_KEYS = Set.of(
            "BG_CONTROLLER_LOGIN",
            "BG_CONTROLLER_PASSWORD",
            "CONSUL_ADMIN_TOKEN",
            "K8S_TOKEN",
            "SSL_SECRET_VALUE",
            "VAULT_TOKEN");

    @TopCommand
    @Inject
    CmdbCli cli;

    @Inject
    InputData inputData;

    @Inject
    SharedData sharedData;

    private final InputStream originalIn = System.in;
    private final PrintStream originalOut = System.out;
    private ByteArrayOutputStream capturedOut;

    private final StringBuffer logCapture = new StringBuffer();
    private final Handler logHandler = new Handler() {
        @Override
        public void publish(LogRecord logRecord) {
            logCapture.append(logRecord.getMessage()).append('\n');
        }

        @Override
        public void flush() {
        }

        @Override
        public void close() {
        }
    };

    @BeforeEach
    void captureStdout() {
        capturedOut = new ByteArrayOutputStream();
        System.setOut(new PrintStream(capturedOut, true, StandardCharsets.UTF_8));
        logCapture.setLength(0);
        Logger.getLogger("").addHandler(logHandler);
    }

    private JsonNode returnedCredentials() throws Exception {
        return normalizedCredentials(new ObjectMapper().readTree(capturedOut.toString(StandardCharsets.UTF_8)));
    }

    private JsonNode normalizedCredentials(JsonNode raw) {
        ObjectNode normalized = new ObjectMapper().createObjectNode();
        raw.fields().forEachRemaining(e -> normalized.set(e.getKey().replace('\\', '/'), e.getValue()));
        return normalized;
    }

    @Test
    void testGenerateEffectiveSetFromDeployPlan(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-01/Inventory/deploy-plan.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");

        CommandLine cmd = new CommandLine(cli);

        int exitCode = cmd.execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json"
        );

        assertEquals(0, exitCode);

        Path expected = FileTestUtils.resource("environments/cluster-01/pl-01/effective-set");

        FileTestUtils.compareFolders(expected, outputPath, returnedCredentials());
    }

    @Test
    void testSensitiveParametersAreWrittenOnlyToCredentials(@TempDir Path tempDir) throws Exception {
        ObjectMapper yamlMapper = new ObjectMapper(new YAMLFactory());
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(
                FileTestUtils.resource("environments/cluster-01/pl-01").toFile(),
                envsPath.resolve("cluster-01/pl-01").toFile());

        Path cloudPath = envsPath.resolve("cluster-01/pl-01/cloud.yml");
        ObjectNode cloud = (ObjectNode) yamlMapper.readTree(cloudPath.toFile());
        ObjectNode vaultConfig = (ObjectNode) cloud.get("vaultConfig");
        vaultConfig.put("enable", true);
        vaultConfig.put("credentialsId", "creds-get-secret");
        yamlMapper.writeValue(cloudPath.toFile(), cloud);

        Path bgDomainPath = envsPath.resolve("cluster-01/pl-01/bg_domain.yml");
        ObjectNode bgDomain = (ObjectNode) yamlMapper.readTree(bgDomainPath.toFile());
        ((ObjectNode) bgDomain.get("controllerNamespace")).put("name", "pl-01-pg");
        yamlMapper.writeValue(bgDomainPath.toFile(), bgDomain);

        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path",
                envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json");

        assertEquals(0, exitCode);
        assertNoSensitiveKeysInPlainParameterFiles(outputPath);

        String outputPrefix = outputPath.toString().replace('\\', '/');
        JsonNode deploymentCredentials = returnedCredentials().get(
                outputPrefix + "/deployment/pg/postgres/values/credentials.yaml");
        assertTrue(deploymentCredentials != null, "Deployment credentials must be generated");
        assertEquals("user-placeholder-123", deploymentCredentials.path("BG_CONTROLLER_LOGIN").asText());
        assertEquals("pass-placeholder-123",
                deploymentCredentials.path("BG_CONTROLLER_PASSWORD").asText());
        assertTrue(deploymentCredentials.has("VAULT_TOKEN"));
        assertEquals("token-placeholder-123", deploymentCredentials.path("CONSUL_ADMIN_TOKEN").asText());
        assertEquals("token-placeholder-123", deploymentCredentials.path("K8S_TOKEN").asText());
        assertCredentialFilesNotOnDisk(outputPath);
    }

    @Test
    void testGenerateEffectiveSetForNamespaceScopedCustomParams(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-01/Inventory/deploy-plan.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");

        CommandLine cmd = new CommandLine(cli);

        int exitCode = cmd.execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@namespace-custom-param/namespace-custom-param.json"
        );

        assertEquals(0, exitCode);

        Path monitoringCustomParams = outputPath.resolve(
                "deployment/monitoring-origin/MONITORING/values/custom-params.yaml");
        assertTrue(Files.exists(monitoringCustomParams));
        assertEquals(0, Files.size(monitoringCustomParams));

        Path pgCustomParams = outputPath.resolve("deployment/pg/postgres/values/custom-params.yaml");
        assertTrue(Files.exists(pgCustomParams));
        FileTestUtils.compareFiles(
                FileTestUtils.resource("namespace-custom-param/pg-custom-params.yaml"),
                pgCustomParams);

        assertEquals("runtime-custom-value-1", runtimeParameters(outputPath, "pg/postgres").get("customparam1"));
        assertFalse(runtimeParameters(outputPath, "monitoring-origin/MONITORING").containsKey("customparam1"));
        assertCredentialFilesNotOnDisk(outputPath);
    }

    @Test
    void testGenerateEffectiveSetRejectsUnknownNamespaceInCustomParams(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-01/Inventory/deploy-plan.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");

        CommandLine cmd = new CommandLine(cli);

        int exitCode = cmd.execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@namespace-custom-param/namespace-custom-param-invalid.json"
        );

        assertNotEquals(0, exitCode);
    }

    @Test
    void testGenerateEffectiveSetRejectsMixedCustomParamsModes(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-01/Inventory/deploy-plan.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");

        CommandLine cmd = new CommandLine(cli);

        int exitCode = cmd.execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@namespace-custom-param/namespace-custom-param-mixed.json"
        );

        assertNotEquals(0, exitCode);
    }

    @Test
    void testGenerateEffectiveSetRejectsPipelineKeyInNamespaceCustomParams(@TempDir Path tempDir) throws Exception {
        assertNotEquals(0, executeWithCustomParams(tempDir,
                "@namespace-custom-param/pipeline-in-namespace.json"));
    }

    @Test
    void testGenerateEffectiveSetRejectsTopLevelPipelineWithNamespaces(@TempDir Path tempDir) throws Exception {
        assertNotEquals(0, executeWithCustomParams(tempDir,
                "@namespace-custom-param/pipeline-with-namespaces.json"));
    }

    private int executeWithCustomParams(Path tempDir, String customParams) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));
        return new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", FileTestUtils.resource(
                        "environments/cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", tempDir.resolve("effective-set").toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", customParams
        );
    }

    @Test
    void testGenerateEffectiveSetForExternalCred(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-02/Inventory/deploy-plan.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        Path consumerSchemaPath = FileTestUtils.resource(
                "environments/cluster-01/pl-02/consumer/consumer-v1.0.schema.json");
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-02/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");

        CommandLine cmd = new CommandLine(cli);

        int exitCode = cmd.execute(
                "--env-id", "cluster-01/pl-02",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d",
                "--pipeline-consumer-specific-schema-path", consumerSchemaPath.toString()
        );

        assertEquals(0, exitCode);

        Path expected = FileTestUtils.resource("environments/cluster-01/pl-02/effective-set");

        FileTestUtils.compareFolders(expected, outputPath, returnedCredentials());
    }

    @Test
    void testCredFilesAreReturnedNotWritten(@TempDir Path tempDir) throws Exception {
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                FileTestUtils.resource("environments/cluster-01/pl-01/Credentials/credentials.yml"))));
        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", FileTestUtils.resource("environments").toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", FileTestUtils.resource("environments/cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json");

        assertEquals(0, exitCode);
        assertCredentialFilesNotOnDisk(outputPath);
        Path expected = FileTestUtils.resource("environments/cluster-01/pl-01/effective-set");
        Set<String> expectedKeys = new HashSet<>();
        try (Stream<Path> files = Files.walk(expected)) {
            files.filter(Files::isRegularFile).filter(FileTestUtils::isCredentialFile).forEach(f ->
                    expectedKeys.add(outputPath.toString().replace('\\', '/') + "/"
                            + expected.relativize(f).toString().replace('\\', '/')));
        }
        JsonNode returned = returnedCredentials();
        assertTrue(returned.isObject());
        Set<String> returnedKeys = new HashSet<>();
        returned.fieldNames().forEachRemaining(returnedKeys::add);
        assertEquals(expectedKeys, returnedKeys);
    }

    @Test
    void testExternalCredentialsFileStillWrittenToDisk(@TempDir Path tempDir) throws Exception {
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                FileTestUtils.resource("environments/cluster-01/pl-02/Credentials/credentials.yml"))));
        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-02",
                "--envs-path", FileTestUtils.resource("environments").toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", FileTestUtils.resource("environments/cluster-01/pl-02/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d",
                "--pipeline-consumer-specific-schema-path",
                FileTestUtils.resource("environments/cluster-01/pl-02/consumer/consumer-v1.0.schema.json").toString());

        assertEquals(0, exitCode);
        assertTrue(Files.exists(outputPath.resolve("external-credential/external-credentials.yaml")));
        JsonNode returned = returnedCredentials();
        returned.fieldNames().forEachRemaining(key -> assertFalse(key.endsWith("external-credentials.yaml")));
    }

    private static final String PL01_CREDS_GET = "${creds.get(\"minio-cred\").password}";
    private static final String PL01_TENANT = "cluster-01/pl-01/tenant.yml";
    private static final String PL01_CLOUD = "cluster-01/pl-01/cloud.yml";
    private static final String PL01_PG_NAMESPACE = "cluster-01/pl-01/Namespaces/pg/namespace.yml";
    private static final String PL01_POSTGRES_APP = "cluster-01/pl-01/Namespaces/pg/Applications/postgres.yml";
    private static final String PL01_MONITORING_APP =
            "cluster-01/pl-01/Namespaces/monitoring-origin/Applications/MONITORING.yml";

    @ParameterizedTest
    @ValueSource(strings = {PL01_TENANT, PL01_CLOUD, PL01_PG_NAMESPACE, PL01_POSTGRES_APP})
    void testCredsGetInTechnicalParametersFailsInLocalMode(String objectFile, @TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, objectFile, "RUNTIME_DB_PASSWORD", PL01_CREDS_GET);

        int exitCode = executePl01(envsPath, tempDir.resolve("effective-set"), "@config.json");

        assertNotEquals(0, exitCode);
        String log = capturedLog();
        assertTrue(log.contains("RUNTIME_DB_PASSWORD"), log);
        assertTrue(log.contains("technicalConfigurationParameters"), log);
        assertTrue(log.contains("deployParameters"), log);
        assertTrue(log.contains("Failed to process application postgres from namespace pg"), log);
        assertFalse(log.contains(minioPassword(envsPath)), "the error must not contain the value");
    }

    @Test
    void testCredsGetDerivedValueInTechnicalParametersFails(@TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, PL01_POSTGRES_APP, "RUNTIME_DB_URL",
                "jdbc://admin:" + PL01_CREDS_GET + "@db");

        int exitCode = executePl01(envsPath, tempDir.resolve("effective-set"), "@config.json");

        assertNotEquals(0, exitCode);
        assertTrue(capturedLog().contains("  - RUNTIME_DB_URL, from the Application"), capturedLog());
    }

    @Test
    void testCredRefInTechnicalParametersFailsInLocalMode(@TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, PL01_POSTGRES_APP, "RUNTIME_REF",
                Map.of("$type", "credRef", "credId", "minio-cred", "property", "password"));

        int exitCode = executePl01(envsPath, tempDir.resolve("effective-set"), "@config.json");

        assertNotEquals(0, exitCode);
        String log = capturedLog();
        assertTrue(log.contains("RUNTIME_REF"), log);
        assertTrue(log.contains("deployParameters"), log);
        assertTrue(log.contains("Failed to process application postgres from namespace pg"), log);
    }

    @Test
    void testCredRefInTechnicalParametersFailsInExternalMode(@TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, "cluster-01/pl-02/Namespaces/ns-test/Applications/vals-app.yml",
                "RUNTIME_REF", Map.of("$type", "credRef", "credId", "app-db-cred", "property", "password"));

        int exitCode = executeGenerate(envsPath, FileTestUtils.resource("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");

        assertNotEquals(0, exitCode, "a Credential Reference must not be dropped silently");
        String log = capturedLog();
        assertTrue(log.contains("RUNTIME_REF"), log);
        assertTrue(log.contains("deployParameters"), log);
        assertTrue(log.contains("Failed to process application vals-app from namespace ns-test"), log);
    }

    @Test
    void testCredsGetInTechnicalParametersFailsInExternalMode(@TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, "cluster-01/pl-02/Namespaces/ns-test/Applications/vals-app.yml",
                "RUNTIME_DB_PASSWORD", "${creds.get(\"app-db-cred\").password}");

        int exitCode = executeGenerate(envsPath, FileTestUtils.resource("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");

        // The credential macro cannot resolve an external Credential, so generation fails before the runtime check
        // runs. In a pipeline run, Environment Instance generation rejects this case earlier.
        assertNotEquals(0, exitCode);
        String log = capturedLog();
        assertTrue(log.contains("Failed to process application vals-app from namespace ns-test"), log);
        assertTrue(log.contains("Failed to resolve parameter RUNTIME_DB_PASSWORD: Credential app-db-cred has a type"
                + " that the credential macro (creds.get) cannot resolve"), log);
    }

    @Test
    void testCredentialsInTwoApplicationsAreAllReported(@TempDir Path tempDir) throws Exception {
        Path envsPath = copyEnvironments(tempDir);
        putTechnicalParameter(envsPath, PL01_POSTGRES_APP, "PG_RUNTIME_SECRET", PL01_CREDS_GET);
        putTechnicalParameter(envsPath, PL01_MONITORING_APP, "MON_RUNTIME_SECRET", PL01_CREDS_GET);

        int exitCode = executePl01(envsPath, tempDir.resolve("effective-set"), "@config.json");

        assertNotEquals(0, exitCode);
        String log = capturedLog();
        assertTrue(log.contains("Failed to process application postgres from namespace pg"), log);
        assertTrue(log.contains("PG_RUNTIME_SECRET"), log);
        assertTrue(log.contains("Failed to process application MONITORING from namespace monitoring-origin"), log);
        assertTrue(log.contains("MON_RUNTIME_SECRET"), log);
    }

    @Test
    void testRuntimeContextHasNoCredentialsFile(@TempDir Path tempDir) throws Exception {
        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executePl01(FileTestUtils.resource("environments"), outputPath, "@config.json");

        assertEquals(0, exitCode);
        JsonNode returned = returnedCredentials();
        returned.fieldNames().forEachRemaining(key ->
                assertFalse(key.contains("/runtime/"), "runtime credentials returned: " + key));
        assertTrue(Files.exists(outputPath.resolve("runtime/pg/postgres/parameters.yaml")));
        assertTrue(Files.exists(outputPath.resolve("runtime/mapping.yaml")));
    }

    @Test
    void testGlobalRuntimeCustomParamsGoToEveryParametersFile(@TempDir Path tempDir) throws Exception {
        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executePl01(FileTestUtils.resource("environments"), outputPath,
                "{\"runtime\":{\"runtime_key\":\"from-custom\"}}");

        assertEquals(0, exitCode);
        assertEquals("from-custom", runtimeParameters(outputPath, "pg/postgres").get("runtime_key"));
        assertEquals("from-custom", runtimeParameters(outputPath, "monitoring-origin/MONITORING").get("runtime_key"));
    }

    @Test
    void testNamespaceScopedRuntimeCustomParamsGoToThatNamespaceOnly(@TempDir Path tempDir) throws Exception {
        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executePl01(FileTestUtils.resource("environments"), outputPath,
                "{\"namespaces\":{\"pg\":{\"runtime\":{\"runtime_key\":\"from-custom\"}}}}");

        assertEquals(0, exitCode);
        assertEquals("from-custom", runtimeParameters(outputPath, "pg/postgres").get("runtime_key"));
        assertFalse(runtimeParameters(outputPath, "monitoring-origin/MONITORING").containsKey("runtime_key"));
    }

    @ParameterizedTest
    @ValueSource(strings = {
            "{\"runtime\":{\"RT_SECRET\":\"${creds.get('minio-cred').password}\"}}",
            "{\"runtime\":{\"RT_SECRET\":{\"$type\":\"credRef\",\"credId\":\"minio-cred\",\"property\":\"password\"}}}",
            "{\"namespaces\":{\"pg\":{\"runtime\":{\"RT_SECRET\":\"${creds.get('minio-cred').password}\"}}}}",
            "{\"namespaces\":{\"pg\":{\"runtime\":{\"nested\":{\"RT_SECRET\":"
                    + "{\"$type\":\"credRef\",\"credId\":\"minio-cred\",\"property\":\"password\"}}}}}}"
    })
    void testCredentialInRuntimeCustomParamsFailsBeforeAnyOutput(String customParams, @TempDir Path tempDir)
            throws Exception {
        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executePl01(FileTestUtils.resource("environments"), outputPath, customParams);

        assertNotEquals(0, exitCode);
        String log = capturedLog();
        assertTrue(log.contains("RT_SECRET"), log);
        assertTrue(log.contains("CUSTOM_PARAMS"), log);
        assertTrue(log.contains("Credentials are not allowed in CUSTOM_PARAMS. Move them to deployParameters:"), log);
        assertFalse(log.contains("minio-cred"), "the error must not contain the value");
        assertFalse(Files.exists(outputPath) && hasAnyFile(outputPath), "no Effective Set output may be written");
    }

    @Test
    void testCredentialInRuntimeCustomParamsIsNotCheckedInVersion1(@TempDir Path tempDir) throws Exception {
        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executePl01(FileTestUtils.resource("environments"), outputPath,
                "{\"runtime\":{\"RT_SECRET\":\"${creds.get('minio-cred').password}\"}}", "v1.0");

        assertEquals(0, exitCode, capturedLog());
        assertFalse(capturedLog().contains("Credentials are not allowed in CUSTOM_PARAMS"));
    }

    private Path copyEnvironments(Path tempDir) throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        FileUtils.copyDirectory(FileTestUtils.resource("configuration").toFile(), tempDir.resolve("configuration").toFile());
        Path appFile = envsPath.resolve(PL01_POSTGRES_APP);
        if (!Files.exists(appFile)) {
            Files.writeString(appFile, "name: \"postgres\"\ndeployParameters: {}\ntechnicalConfigurationParameters: {}\n");
        }
        Path monitoringFile = envsPath.resolve(PL01_MONITORING_APP);
        if (!Files.exists(monitoringFile)) {
            Files.createDirectories(monitoringFile.getParent());
            Files.writeString(monitoringFile,
                    "name: \"MONITORING\"\ndeployParameters: {}\ntechnicalConfigurationParameters: {}\n");
        }
        return envsPath;
    }

    private static void putTechnicalParameter(Path envsPath, String objectFile, String key, Object value)
            throws Exception {
        ObjectMapper yaml = new ObjectMapper(new YAMLFactory());
        Path file = envsPath.resolve(objectFile);
        ObjectNode root = (ObjectNode) yaml.readTree(file.toFile());
        JsonNode existing = root.get("technicalConfigurationParameters");
        ObjectNode technical = existing instanceof ObjectNode ? (ObjectNode) existing : yaml.createObjectNode();
        technical.set(key, yaml.valueToTree(value));
        root.set("technicalConfigurationParameters", technical);
        yaml.writeValue(file.toFile(), root);
    }

    private static String minioPassword(Path envsPath) throws Exception {
        JsonNode creds = new ObjectMapper(new YAMLFactory())
                .readTree(envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml").toFile());
        return creds.path("minio-cred").path("data").path("password").asText();
    }

    private int executePl01(Path envsPath, Path outputPath, String customParams) throws Exception {
        return executePl01(envsPath, outputPath, customParams, "v2.0");
    }

    private int executePl01(Path envsPath, Path outputPath, String customParams, String effectiveSetVersion)
            throws Exception {
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));
        return new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", effectiveSetVersion,
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", customParams);
    }

    private static Map<String, Object> runtimeParameters(Path outputPath, String namespaceAndApp) throws Exception {
        Map<String, Object> params = new ObjectMapper(new YAMLFactory()).readValue(
                outputPath.resolve("runtime/" + namespaceAndApp + "/parameters.yaml").toFile(),
                new TypeReference<Map<String, Object>>() {
                });
        return params == null ? Map.of() : params;
    }

    private static boolean hasAnyFile(Path dir) throws Exception {
        try (Stream<Path> files = Files.walk(dir)) {
            return files.anyMatch(Files::isRegularFile);
        }
    }

    private String capturedLog() {
        return logCapture.toString();
    }

    private void assertCredentialFilesNotOnDisk(Path outputPath) throws Exception {
        try (Stream<Path> files = Files.walk(outputPath)) {
            assertTrue(files.filter(Files::isRegularFile).noneMatch(FileTestUtils::isCredentialFile));
        }
    }

    @Test
    void testGenerateEffectiveSetSkipsAppsInCleanedNamespace(@TempDir Path tempDir) throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        Path pgNamespace = envsPath.resolve("cluster-01/pl-01/Namespaces/pg/namespace.yml");
        Files.writeString(pgNamespace, Files.readString(pgNamespace).replaceFirst(
                "(?m)^name: ", "cleaned: true\nname: "));

        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));
        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json");

        assertEquals(0, exitCode);
        assertFalse(Files.exists(outputPath.resolve("deployment/pg/.cleaned")));
        assertFalse(Files.exists(outputPath.resolve("runtime/pg/.cleaned")));
        assertFalse(Files.exists(outputPath.resolve("cleanup")));
        Path postgresAppDir = outputPath.resolve("deployment/pg/postgres");
        if (Files.isDirectory(postgresAppDir)) {
            assertTrue(FileUtils.listFiles(postgresAppDir.toFile(), null, true).isEmpty(),
                    "Cleaned namespace must not emit deployment files for postgres");
        }
    }

    @Test
    void testGenerateCleanupContextForEveryNamespaceIncludingNamespaceWithoutApplication(@TempDir Path tempDir)
            throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        Path emptyNamespace = envsPath.resolve("cluster-01/pl-01/Namespaces/empty/namespace.yml");
        Files.createDirectories(emptyNamespace.getParent());
        Files.writeString(emptyNamespace, Files.readString(
                envsPath.resolve("cluster-01/pl-01/Namespaces/pg/namespace.yml"))
                .replace("pl-01-pg", "pl-01-empty"));
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml"))));

        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--generate-cleanup-context",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c");

        assertEquals(0, exitCode);
        assertTrue(Files.exists(outputPath.resolve("cleanup/pg/parameters.yaml")));
        assertTrue(Files.exists(outputPath.resolve("cleanup/monitoring-origin/parameters.yaml")));
        assertTrue(Files.exists(outputPath.resolve("cleanup/empty/parameters.yaml")));
        assertTrue(Files.readString(outputPath.resolve("cleanup/mapping.yaml")).contains("pl-01-empty"));
        String outputPrefix = outputPath.toString().replace('\\', '/');
        assertFalse(Files.readString(outputPath.resolve("cleanup/pg/parameters.yaml"))
                        .contains("CONSUL_ADMIN_TOKEN:"),
                "CONSUL_ADMIN_TOKEN must not be emitted to cleanup parameters");
        assertFalse(Files.readString(outputPath.resolve("cleanup/pg/parameters.yaml"))
                        .contains("K8S_TOKEN:"),
                "K8S_TOKEN must not be emitted to cleanup parameters");
        JsonNode cleanupCredentials = returnedCredentials().get(outputPrefix + "/cleanup/pg/credentials.yaml");
        assertTrue(cleanupCredentials != null && cleanupCredentials.has("CONSUL_ADMIN_TOKEN"),
                "CONSUL_ADMIN_TOKEN must be emitted to cleanup credentials");
        assertTrue(cleanupCredentials.has("K8S_TOKEN"),
                "K8S_TOKEN must be emitted to cleanup credentials");
        assertEquals("token-placeholder-123", cleanupCredentials.get("CONSUL_ADMIN_TOKEN").asText());
        assertEquals("token-placeholder-123", cleanupCredentials.get("K8S_TOKEN").asText());
        assertFalse(Files.exists(outputPath.resolve("deployment/empty/.cleaned")));
        assertFalse(Files.exists(outputPath.resolve("runtime/empty/.cleaned")));
    }

    private void assertNoSensitiveKeysInPlainParameterFiles(Path outputPath) throws Exception {
        try (Stream<Path> files = Files.walk(outputPath)) {
            for (Path file : (Iterable<Path>) files
                    .filter(this::isPlainParameterFile)::iterator) {
                assertNoSensitiveKeys(new ObjectMapper(new YAMLFactory()).readTree(file.toFile()), file);
            }
        }
    }

    private boolean isPlainParameterFile(Path path) {
        String fileName = path.getFileName().toString();
        return fileName.equals("parameters.yaml")
                || fileName.endsWith("-parameters.yaml")
                || fileName.equals("custom-params.yaml");
    }

    private void assertNoSensitiveKeys(JsonNode node, Path file) {
        if (node == null || node.isValueNode()) {
            return;
        }
        if (node.isObject()) {
            node.fields().forEachRemaining(entry -> {
                assertFalse(SENSITIVE_PARAMETER_KEYS.contains(entry.getKey()),
                        () -> "Sensitive key '" + entry.getKey() + "' found in " + file);
                assertNoSensitiveKeys(entry.getValue(), file);
            });
        } else {
            node.forEach(child -> assertNoSensitiveKeys(child, file));
        }
    }

    @Test
    void testUniqForAppAndUniqForRunNestUnderSameDeployPostfix(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path deployPlanPath = FileTestUtils.resource(
                "environments/cluster-01/pl-02/Inventory/deploy-plan-uniq-mixed.yml");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");

        Path outputPath = tempDir.resolve("effective-set");

        int exitCode = executeGenerate(envsPath, sbomsPath, deployPlanPath, registriesPath, outputPath,
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");

        assertEquals(0, exitCode);

        assertTrue(Files.isDirectory(outputPath.resolve("deployment/ns-test/eso-app/values")));
        assertTrue(Files.isDirectory(outputPath.resolve("runtime/ns-test/eso-app")));

        assertTrue(Files.isDirectory(outputPath.resolve(
                "deployment/ns-test/vals-app/0190c7e2-1a2b-7c3d-8e4f-5a6b7c8d9e0f/values")));
        assertTrue(Files.isDirectory(outputPath.resolve(
                "runtime/ns-test/vals-app/0190c7e2-1a2b-7c3d-8e4f-5a6b7c8d9e0f")));
    }

    @Test
    void testUniqForVersionAndUniqForRunSurviveAcrossRuns(@TempDir Path tempDir) throws Exception {
        Path envsPath = FileTestUtils.resource("environments");
        Path sbomsPath = FileTestUtils.resource("sboms");
        Path registriesPath = FileTestUtils.resource("configuration/registry.yml");
        Path outputPath = tempDir.resolve("effective-set");

        int firstExitCode = executeGenerate(envsPath, sbomsPath,
                FileTestUtils.resource("environments/cluster-01/pl-02/Inventory/deploy-plan-uniq-run1.yml"),
                registriesPath, outputPath, "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertEquals(0, firstExitCode);

        resetInputData(inputData);
        resetSharedData(sharedData);

        int secondExitCode = executeGenerate(envsPath, sbomsPath,
                FileTestUtils.resource("environments/cluster-01/pl-02/Inventory/deploy-plan-uniq-run2.yml"),
                registriesPath, outputPath, "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertEquals(0, secondExitCode);

        assertTrue(Files.isDirectory(outputPath.resolve(
                "deployment/ns-test/eso-app/0.1.0-delivery-20261115.141230-4-RELEASE/values")));
        assertTrue(Files.isDirectory(outputPath.resolve(
                "deployment/ns-test/eso-app/0.2.0-delivery-20261115.141230-4-RELEASE/values")));
        assertTrue(Files.isDirectory(outputPath.resolve(
                "runtime/ns-test/eso-app/0.1.0-delivery-20261115.141230-4-RELEASE")));
        assertTrue(Files.isDirectory(outputPath.resolve(
                "runtime/ns-test/eso-app/0.2.0-delivery-20261115.141230-4-RELEASE")));

        assertTrue(Files.isDirectory(outputPath.resolve(
                "deployment/ns-test/vals-app/0190c7e2-1a2b-7c3d-8e4f-5a6b7c8d9e0f/values")));
        assertTrue(Files.isDirectory(outputPath.resolve(
                "deployment/ns-test/vals-app/0190c7e2-2b3c-8d4e-9f5a-6b7c8d9e0f1a/values")));
    }

    @Test
    void testNamespaceBaselineAndOverrideReachEffectiveSet(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        setObjectProfile(envsPath, NS_FILE, "ns-over", "dev");
        writeProfile(envsPath, "ns-over", "prod");

        assertEquals(Map.of("BASELINE_MEMORY", "prod-mem", "REPLICAS", 5, "OVERRIDE_CPU", "700m"),
                profileParams(generateProfileEs(tempDir, envsPath)));
    }

    @Test
    void testApplicationBaselineReachesEffectiveSet(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        setObjectProfile(envsPath, NS_FILE, "ns-over", "dev");
        Path profiles = envsPath.resolve("cluster-01/pl-02/Profiles");
        Files.createDirectories(profiles);
        Files.writeString(profiles.resolve("ns-over.yml"), """
                name: "ns-over"
                baseline: "dev"
                applications:
                  - name: "vals-app"
                    baseline: "prod"
                    services:
                      - name: "alertmanager"
                        parameters:
                          - name: "REPLICAS"
                            value: 5
                """);

        assertEquals(Map.of("BASELINE_MEMORY", "prod-mem", "REPLICAS", 5),
                profileParams(generateProfileEs(tempDir, envsPath)));
    }

    @Test
    void testWarnsOnceForExplicitReferenceToApplicationMissingFromNamespaceAndCloud(@TempDir Path tempDir)
            throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        Path applicationFile = envsPath.resolve("cluster-01/pl-02/Namespaces/ns-test/Applications/vals-app.yml");
        ObjectMapper yaml = new ObjectMapper(new YAMLFactory());
        ObjectNode application = (ObjectNode) yaml.readTree(applicationFile.toFile());
        ObjectNode deployParameters = (ObjectNode) application.path("deployParameters");
        deployParameters.put("MISSING_APP_REFERENCE_1", "<<application.missing-app.PARAM>>");
        deployParameters.put("MISSING_APP_REFERENCE_2", "<<application.missing-app.OTHER_PARAM>>");
        yaml.writerWithDefaultPrettyPrinter().writeValue(applicationFile.toFile(), application);

        int exitCode = executeGenerate(envsPath, tempDir.resolve("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");

        assertEquals(0, exitCode);
        String warning = "Application missing-app";
        assertEquals(1, capturedLog().lines().filter(line -> line.contains(warning)).count());
        assertTrue(capturedLog().contains("(namespace ns-test)"));
    }

    @Test
    void testNamespaceObjectBaselineReachesEffectiveSet(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        Path file = envsPath.resolve(NS_FILE);
        Files.writeString(file, Files.readString(file) + "\nprofile:\n  baseline: \"dev\"\n");

        assertEquals(Map.of("BASELINE_MEMORY", "dev-mem", "REPLICAS", 1),
                profileParams(generateProfileEs(tempDir, envsPath)));
    }

    @Test
    void testCloudSideUsedWhenNamespaceHasNoProfileSignal(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        setObjectProfile(envsPath, CLOUD_FILE, "cloud-over", "dev");
        writeProfile(envsPath, "cloud-over", "prod");

        assertEquals(Map.of("BASELINE_MEMORY", "prod-mem", "REPLICAS", 5, "OVERRIDE_CPU", "700m"),
                profileParams(generateProfileEs(tempDir, envsPath)));
    }

    @Test
    void testProfileServiceWithoutParametersFails(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        setObjectProfile(envsPath, NS_FILE, "ns-over", "dev");
        Path profiles = envsPath.resolve("cluster-01/pl-02/Profiles");
        Files.createDirectories(profiles);
        Files.writeString(profiles.resolve("ns-over.yml"), """
                name: "ns-over"
                applications:
                  - name: "vals-app"
                    services:
                      - name: "alertmanager"
                """);

        int exitCode = executeGenerate(envsPath, tempDir.resolve("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertNotEquals(0, exitCode);
    }

    @Test
    void testSbomWithoutAppChartFails(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        ObjectMapper json = new ObjectMapper();
        Path sbom = tempDir.resolve("sboms").resolve(VALS_APP_SBOM);
        ObjectNode root = (ObjectNode) json.readTree(sbom.toFile());
        ArrayNode components = (ArrayNode) root.path("components");
        for (int i = components.size() - 1; i >= 0; i--) {
            if ("application/vnd.qubership.app.chart".equals(components.get(i).path("mime-type").asText())) {
                components.remove(i);
            }
        }
        json.writerWithDefaultPrettyPrinter().writeValue(sbom.toFile(), root);

        int exitCode = executeGenerate(envsPath, tempDir.resolve("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertNotEquals(0, exitCode);
    }

    @Test
    void testSbomWithBlankAppChartNameFails(@TempDir Path tempDir) throws Exception {
        Path envsPath = prepareProfileEnv(tempDir);
        ObjectMapper json = new ObjectMapper();
        Path sbom = tempDir.resolve("sboms").resolve(VALS_APP_SBOM);
        ObjectNode root = (ObjectNode) json.readTree(sbom.toFile());
        for (var component : root.path("components")) {
            if ("application/vnd.qubership.app.chart".equals(component.path("mime-type").asText())) {
                ((ObjectNode) component).put("name", "");
            }
        }
        json.writerWithDefaultPrettyPrinter().writeValue(sbom.toFile(), root);

        int exitCode = executeGenerate(envsPath, tempDir.resolve("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), tempDir.resolve("effective-set"),
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertNotEquals(0, exitCode);
    }

    private static final String NS_FILE ="cluster-01/pl-02/Namespaces/ns-test/namespace.yml";
    private static final String CLOUD_FILE = "cluster-01/pl-02/cloud.yml";
    private static final String VALS_APP_SBOM = "vals-app/vals-app-0.1.0-20261215.141230-3-RELEASE.sbom.json";
    private static final Set<String> BASE_SERVICE_KEYS = Set.of("ARTIFACT_DESCRIPTOR_VERSION", "DEPLOYMENT_RESOURCE_NAME",
            "DEPLOYMENT_SESSION_ID", "DEPLOYMENT_VERSION", "DOCKER_TAG", "IMAGE_REPOSITORY", "MANAGED_BY",
            "SERVICE_NAME", "TAG");

    private Path prepareProfileEnv(Path tempDir) throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        FileUtils.copyDirectory(FileTestUtils.resource("configuration").toFile(), tempDir.resolve("configuration").toFile());
        Path sbomsPath = tempDir.resolve("sboms");
        FileUtils.copyDirectory(FileTestUtils.resource("sboms").toFile(), sbomsPath.toFile());
        ObjectMapper json = new ObjectMapper();
        Path sbom = sbomsPath.resolve(VALS_APP_SBOM);
        ObjectNode root = (ObjectNode) json.readTree(sbom.toFile());
        ArrayNode data = json.createArrayNode()
                .add(baselineData(json, "dev", "BASELINE_MEMORY: dev-mem\nREPLICAS: 1\n"))
                .add(baselineData(json, "prod", "BASELINE_MEMORY: prod-mem\nREPLICAS: 2\n"));
        ObjectNode baselineComponent = json.createObjectNode()
                .put("type", "data")
                .put("mime-type", "application/vnd.qubership.resource-profile-baseline")
                .put("bom-ref", "BomRef.profile-baselines")
                .set("data", data);
        ((ArrayNode) root.path("components").get(0).path("components")).add(baselineComponent);
        json.writerWithDefaultPrettyPrinter().writeValue(sbom.toFile(), root);
        return envsPath;
    }

    private static ObjectNode baselineData(ObjectMapper json, String name, String yaml) {
        ObjectNode attachment = json.createObjectNode()
                .put("contentType", "application/yaml")
                .put("encoding", "base64")
                .put("content", Base64.getEncoder().encodeToString(yaml.getBytes(StandardCharsets.UTF_8)));
        ObjectNode contents = json.createObjectNode().set("attachment", attachment);
        return json.createObjectNode()
                .put("type", "configuration")
                .put("name", name + ".yaml")
                .set("contents", contents);
    }

    private static void setObjectProfile(Path envsPath, String objectFile, String name, String baseline) throws Exception {
        Path file = envsPath.resolve(objectFile);
        Files.writeString(file, Files.readString(file)
                + "\nprofile:\n  name: \"" + name + "\"\n  baseline: \"" + baseline + "\"\n");
    }

    private static void writeProfile(Path envsPath, String name, String baseline) throws Exception {
        String profile = "name: \"" + name + "\"\nbaseline: \"" + baseline + "\"\n" + """
                applications:
                  - name: "vals-app"
                    services:
                      - name: "alertmanager"
                        parameters:
                          - name: "REPLICAS"
                            value: 5
                          - name: "OVERRIDE_CPU"
                            value: "700m"
                """;
        Path profiles = envsPath.resolve("cluster-01/pl-02/Profiles");
        Files.createDirectories(profiles);
        Files.writeString(profiles.resolve(name + ".yml"), profile);
    }

    private Path generateProfileEs(Path tempDir, Path envsPath) throws Exception {
        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = executeGenerate(envsPath, tempDir.resolve("sboms"),
                envsPath.resolve("cluster-01/pl-02/Inventory/deploy-plan.yml"),
                FileTestUtils.resource("configuration/registry.yml"), outputPath,
                "d3ef5cc0-df5c-42b7-82a8-b1aaaca8532d");
        assertEquals(0, exitCode);
        return outputPath;
    }

    private static Map<String, Object> profileParams(Path outputPath) throws Exception {
        Path params = outputPath.resolve(
                "deployment/ns-test/vals-app/values/per-service-parameters/vals-app/deployment-parameters.yaml");
        Map<String, Map<String, Object>> services = new ObjectMapper(new YAMLFactory()).readValue(params.toFile(),
                new TypeReference<Map<String, Map<String, Object>>>() {
                });
        Map<String, Object> values = services.get("alertmanager");
        values.keySet().removeAll(BASE_SERVICE_KEYS);
        return values;
    }

    private int executeGenerate(Path envsPath, Path sbomsPath, Path deployPlanPath, Path registriesPath,
                                 Path outputPath, String deploymentSessionId) throws Exception {
        System.setIn(new ByteArrayInputStream(Files.readAllBytes(
                envsPath.resolve("cluster-01/pl-02/Credentials/credentials.yml"))));
        CommandLine cmd = new CommandLine(cli);
        return cmd.execute(
                "--env-id", "cluster-01/pl-02",
                "--envs-path", envsPath.toString(),
                "--sboms-path", sbomsPath.toString(),
                "--deploy-plan-path", deployPlanPath.toString(),
                "--registries", registriesPath.toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=" + deploymentSessionId
        );
    }

    @Test
    void testGenerateEffectiveSetReadsEnvCredsFromStdin(@TempDir Path tempDir) throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        Path credsFile = envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml");
        byte[] creds = Files.readAllBytes(credsFile);
        Files.delete(credsFile);
        System.setIn(new ByteArrayInputStream(creds));

        Path outputPath = tempDir.resolve("effective-set");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json");

        assertEquals(0, exitCode);
        FileTestUtils.compareFolders(FileTestUtils.resource("environments/cluster-01/pl-01/effective-set"), outputPath,
                returnedCredentials());
    }

    @Test
    void testGenerateEffectiveSetWritesCredsToCredsOutput(@TempDir Path tempDir) throws Exception {
        Path envsPath = tempDir.resolve("environments");
        FileUtils.copyDirectory(FileTestUtils.resource("environments").toFile(), envsPath.toFile());
        Path credsFile = envsPath.resolve("cluster-01/pl-01/Credentials/credentials.yml");
        byte[] creds = Files.readAllBytes(credsFile);
        Files.delete(credsFile);
        System.setIn(new ByteArrayInputStream(creds));

        Path outputPath = tempDir.resolve("effective-set");
        Path credsOutput = tempDir.resolve("creds.json");
        int exitCode = new CommandLine(cli).execute(
                "--env-id", "cluster-01/pl-01",
                "--envs-path", envsPath.toString(),
                "--sboms-path", FileTestUtils.resource("sboms").toString(),
                "--deploy-plan-path", envsPath.resolve("cluster-01/pl-01/Inventory/deploy-plan.yml").toString(),
                "--registries", FileTestUtils.resource("configuration/registry.yml").toString(),
                "--output", outputPath.toString(),
                "--effective-set-version", "v2.0",
                "--extra_params", "DEPLOYMENT_SESSION_ID=6d5a6ce9-0b55-429d-8877-f7a88dae3d9c",
                "--custom-params", "@config.json",
                "--creds-output", credsOutput.toString());

        assertEquals(0, exitCode);
        assertEquals("", capturedOut.toString(StandardCharsets.UTF_8));
        String customParamsKey = outputPath.toString().replace('\\', '/')
                + "/deployment/pg/postgres/values/custom-params.yaml";
        JsonNode returned = normalizedCredentials(new ObjectMapper().readTree(credsOutput.toFile()));
        assertTrue(returned.has(customParamsKey), "Custom Params must be returned through creds-output");
        assertFalse(Files.exists(outputPath.resolve("deployment/pg/postgres/values/custom-params.yaml")),
                "Custom Params must not be written to disk when creds-output is enabled");
        FileTestUtils.compareFolders(FileTestUtils.resource("environments/cluster-01/pl-01/effective-set"), outputPath,
                returned);
    }

    @AfterEach
    void tearDown() {
        Logger.getLogger("").removeHandler(logHandler);
        System.setOut(originalOut);
        System.setIn(originalIn);
        resetInputData(inputData);
        resetSharedData(sharedData);
    }

    private void resetInputData(InputData inputData) {
        if (inputData != null) {
            inputData.setNamespaceDTOMap(new HashMap<>());
            inputData.setCredentialDTOMap(new HashMap<>());
            inputData.setProfileFullDtoMap(new HashMap<>());
            inputData.setConsumerDTOMap(new HashMap<>());
            inputData.setRegistryDTOMap(new HashMap<>());
            inputData.setSecretStoreDTOMap(new HashMap<>());
            inputData.setClusterMap(new HashMap<>());
            inputData.setTenantDTO(null);
            inputData.setCloudDTO(null);
            inputData.setCompositeStructureDTO(null);
            inputData.setBgDomainEntityDTO(null);
            inputData.setSolutionBomDTO(Optional.empty());
            inputData.setExternalOnly(false);
        }
    }

    private void resetSharedData(SharedData sharedData) {
        if (sharedData != null) {
            sharedData.setCustomPipelineParamMap(Collections.emptyMap());
            sharedData.setNamespaceScopedCustomParams(false);
            sharedData.setCustomDeployParamMap(Collections.emptyMap());
            sharedData.setCustomRuntimeParamMap(Collections.emptyMap());
            sharedData.setNamespaceCustomDeployParamMap(Collections.emptyMap());
            sharedData.setNamespaceCustomRuntimeParamMap(Collections.emptyMap());
            sharedData.setCustomParamsNamespaceKeys(Collections.emptySet());
            sharedData.setDeployPlanPath(Optional.empty());
            sharedData.setGenerateCleanupContext(false);
            sharedData.setCredsOutput(null);
        }
    }
}
