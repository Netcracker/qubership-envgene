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

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.SneakyThrows;
import org.apache.commons.lang3.StringUtils;
import org.apache.commons.lang3.exception.ExceptionUtils;
import org.qubership.cloud.devops.cli.parser.CliParameterParser;
import org.qubership.cloud.devops.cli.pojo.dto.shared.EffectiveSetVersion;
import org.qubership.cloud.devops.cli.pojo.dto.shared.SharedData;
import org.qubership.cloud.devops.cli.repository.implementation.FileDataRepositoryImpl;
import org.qubership.cloud.devops.cli.warmup.AppCdsWarmup;
import jakarta.inject.Inject;
import lombok.extern.slf4j.Slf4j;
import picocli.CommandLine;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.Callable;

import static org.qubership.cloud.devops.cli.exceptions.constants.ExceptionMessage.EFFECTIVE_SET_FAILED;
import static org.qubership.cloud.devops.commons.utils.ConsoleLogger.*;

@Slf4j
@CommandLine.Command(name = "generate-effective-set", mixinStandardHelpOptions = true, description = "generate effective parameter set")
public class CmdbCli implements Callable<Integer> {

    @CommandLine.ArgGroup(exclusive = false, multiplicity = "1")
    EnvCommandSpace envParams;

    @Inject
    SharedData sharedData;

    @Inject
    FileDataRepositoryImpl fileDataRepository;

    @Inject
    CliParameterParser parser;

    @Override
    public Integer call() {
        if (Boolean.getBoolean("envgene.appcds.warmup")) {
            logInfo("AppCDS warmup mode: generating the archive and skipping effective set generation");
            AppCdsWarmup.run(sharedData, fileDataRepository, parser);
            return 0;
        }
        initializeParams();
        try {
            Instant start = Instant.now();
            logInfo("Starting effective set generation");
            fileDataRepository.prepareProcessingEnv();
            parser.generateEffectiveSet();
            logInfo("Successfully generated the effective set");
            Instant end = Instant.now();
            Duration timeElapsed = Duration.between(start, end);
            logInfo("Total Time taken: " + timeElapsed.toMillis() + " milliseconds");
            return 0;
        } catch (Exception e) {
            logError(String.format(EFFECTIVE_SET_FAILED, e.getMessage()));
            logError(String.format("Stack trace: %s", ExceptionUtils.getStackTrace(e)));
            return 1;
        }
    }

    private void initializeParams() {
        if (envParams.outputDir == null || envParams.outputDir.isEmpty()) {
            envParams.outputDir = String.format("%s/%s/%s/", envParams.envsPath, envParams.envId, "effective-set");
        }
        setSharedData();
    }

    private void validateVersionDependentParams(EffectiveSetVersion version) {
        if (version == EffectiveSetVersion.V1_0) {
            List<String> missingParams = new ArrayList<>();

            if (StringUtils.isEmpty(envParams.deployPlanPath)) {
                missingParams.add("--deploy-plan-path");
            }
            if (StringUtils.isEmpty(envParams.sbomsPath)) {
                missingParams.add("--sboms-path");
            }
            if (StringUtils.isEmpty(envParams.registryPath)) {
                missingParams.add("--registries");
            }

            if (!missingParams.isEmpty()) {
                throw new IllegalArgumentException(
                        "For version v1.0 the following parameters are mandatory but missing: "
                                + String.join(", ", missingParams)
                );
            }
        }
    }

    @SneakyThrows
    private void setSharedData() {
        EffectiveSetVersion effectiveVersion = EffectiveSetVersion.fromString(envParams.version);
        sharedData.setEffectiveSetVersion(effectiveVersion);
        validateVersionDependentParams(effectiveVersion);
        sharedData.setEnvId(envParams.envId);
        sharedData.setEnvsPath(envParams.envsPath);
        sharedData.setSbomsPath(Optional.ofNullable(envParams.sbomsPath));
        sharedData.setDeployPlanPath(Optional.ofNullable(envParams.deployPlanPath));
        sharedData.setRegistryPath(Optional.ofNullable(envParams.registryPath));
        sharedData.setOutputDir(envParams.outputDir);
        sharedData.setCredsOutput(envParams.credsOutput);
        sharedData.setPcsspPaths(envParams.pcssp != null ? List.of(envParams.pcssp) : new ArrayList<>());
        sharedData.setGenerateCleanupContext(envParams.generateCleanupContext);
        prepareCustomParameters(getCustomParams(envParams.customParams));
        populateDeploymentSessionId(envParams.extraParams);
    }

    @SneakyThrows
    private String getCustomParams(String customParams) {
        if (StringUtils.isNotEmpty(customParams) &&
                customParams.startsWith("@")) {
            String fileName = customParams.substring(1);
            Path projectRoot = Paths.get(System.getProperty("user.dir"));
            Path path = projectRoot
                    .resolve("src/test/resources")
                    .resolve(fileName)
                    .normalize();
            customParams = Files.readString(path);
        }
        return customParams;
    }

    private void prepareCustomParameters(String customParams) throws JsonProcessingException {
        if (StringUtils.isEmpty(customParams)) {
            return;
        }
        ObjectMapper mapper = new ObjectMapper();
        JsonNode root = mapper.readTree(customParams);
        boolean hasNamespaces = root.has("namespaces");
        boolean hasGlobal = root.has("deployment") || root.has("runtime") || root.has("pipeline");
        if (hasNamespaces && hasGlobal) {
            throw new IllegalArgumentException(
                    "CUSTOM_PARAMS cannot contain both top-level deployment/runtime/pipeline and namespaces keys");
        }
        if (hasNamespaces) {
            parseNamespaceScopedCustomParams(mapper, root.get("namespaces"));
            return;
        }
        if (root.has("deployment")) {
            sharedData.setCustomDeployParamMap(mapper.convertValue(root.get("deployment"), new TypeReference<>() {
            }));
        }
        if (root.has("runtime")) {
            sharedData.setCustomRuntimeParamMap(mapper.convertValue(root.get("runtime"), new TypeReference<>() {
            }));
        }
        if (root.has("pipeline")) {
            sharedData.setCustomPipelineParamMap(mapper.convertValue(root.get("pipeline"), new TypeReference<>() {
            }));
        }
    }

    private void parseNamespaceScopedCustomParams(ObjectMapper mapper, JsonNode namespaces) {
        if (namespaces == null || !namespaces.isObject()) {
            throw new IllegalArgumentException("CUSTOM_PARAMS namespaces must be a JSON object");
        }
        Map<String, Map<String, Object>> deployByNamespace = new HashMap<>();
        Map<String, Map<String, Object>> runtimeByNamespace = new HashMap<>();
        Set<String> namespaceKeys = new HashSet<>();
        namespaces.fields().forEachRemaining(entry -> {
            String namespace = entry.getKey();
            namespaceKeys.add(namespace);
            JsonNode namespaceNode = entry.getValue();
            if (namespaceNode.has("pipeline")) {
                throw new IllegalArgumentException("CUSTOM_PARAMS namespaces." + namespace
                        + " cannot contain 'pipeline'; it is only allowed at the top level");
            }
            if (namespaceNode.has("deployment")) {
                deployByNamespace.put(namespace, mapper.convertValue(namespaceNode.get("deployment"), new TypeReference<>() {
                }));
            }
            if (namespaceNode.has("runtime")) {
                runtimeByNamespace.put(namespace, mapper.convertValue(namespaceNode.get("runtime"), new TypeReference<>() {
                }));
            }
        });
        sharedData.setNamespaceScopedCustomParams(true);
        sharedData.setNamespaceCustomDeployParamMap(deployByNamespace);
        sharedData.setNamespaceCustomRuntimeParamMap(runtimeByNamespace);
        sharedData.setCustomParamsNamespaceKeys(namespaceKeys);
    }


    private void populateDeploymentSessionId(String[] extraParams) {
        if (extraParams != null) {
            Arrays.stream(extraParams).forEach(key -> {
                if (key.contains("DEPLOYMENT_SESSION_ID")) {
                    String[] deployString = key.split("=");
                    sharedData.setDeploymentSessionId(deployString[1]);
                }
            });
        }
        if (StringUtils.isEmpty(sharedData.getDeploymentSessionId())) {
            sharedData.setDeploymentSessionId(UUID.randomUUID().toString());
        }
    }

    static class EnvCommandSpace {

        @CommandLine.Option(names = {"-e", "--env-id"}, description = "cluster-name/environment-name", required = true)
        String envId;

        @CommandLine.Option(names = {"-ep", "--envs-path"}, description = "Path to environments folder", defaultValue = "./", required = true)
        String envsPath;

        @CommandLine.Option(names = {"-sp", "--sboms-path"}, description = "Path to the folder with Application and Environment Template SBOMs")
        String sbomsPath;

        @CommandLine.Option(names = {"-dpp", "--deploy-plan-path"}, description = "Path to deploy plan YAML list")
        String deployPlanPath;

        @CommandLine.Option(names = {"-r", "--registries"}, description = "Path to the registry configuration")
        String registryPath;

        @CommandLine.Option(names = {"-o", "--output"}, description = "Output directory", required = true)
        String outputDir;

        @CommandLine.Option(names = {"-esv", "--effective-set-version"}, description = "Effective Set Version", defaultValue = "v2.0")
        String version;

        @CommandLine.Option(names = {"-pcssp", "--pipeline-consumer-specific-schema-path"}, description = "Pipeline Consumer Specific path")
        String[] pcssp;

        @CommandLine.Option(names = {"-ex", "--extra_params"}, description = "Additional params that used to generate effective set")
        String[] extraParams;

        @CommandLine.Option(names = "--generate-cleanup-context", description = "Generate cleanup context for every namespace")
        boolean generateCleanupContext;

        @CommandLine.Option(names = {"-cp", "--custom-params"}, description = "Custom Parameters")
        String customParams;

        @CommandLine.Option(names = "--creds-output", description = "File to write the credential files JSON to, standard output when not set")
        String credsOutput;

    }

}
