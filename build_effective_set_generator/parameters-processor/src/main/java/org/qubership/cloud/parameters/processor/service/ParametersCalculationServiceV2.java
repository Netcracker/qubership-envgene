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

package org.qubership.cloud.parameters.processor.service;

import jakarta.enterprise.context.ApplicationScoped;
import jakarta.inject.Inject;
import org.apache.commons.codec.digest.DigestUtils;
import org.apache.commons.collections4.MapUtils;
import org.apache.commons.lang3.ObjectUtils;
import org.qubership.cloud.devops.commons.pojo.extcreds.ExtCredEntities;
import org.qubership.cloud.devops.commons.pojo.parameterset.CustomParameterDTO;
import org.qubership.cloud.devops.commons.utils.Parameter;
import org.qubership.cloud.devops.commons.utils.ParameterUtils;
import org.qubership.cloud.devops.commons.utils.RuntimeCredentialScanner;
import org.qubership.cloud.devops.commons.utils.constant.ExternalCredConstants;
import org.qubership.cloud.devops.commons.utils.extcreds.ExternalCredUtils;
import org.qubership.cloud.parameters.processor.ParametersProcessor;
import org.qubership.cloud.parameters.processor.dto.DeployerInputs;
import org.qubership.cloud.parameters.processor.dto.ParameterBundle;
import org.qubership.cloud.parameters.processor.dto.ParameterType;
import org.qubership.cloud.parameters.processor.dto.Params;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.nio.charset.StandardCharsets;
import java.util.*;

import static org.qubership.cloud.devops.commons.exceptions.constant.ExceptionAdditionalInfoMessages.RUNTIME_TECHNICAL_PARAMS_CREDENTIALS;
import static org.qubership.cloud.devops.commons.utils.constant.ApplicationConstants.*;
import static org.qubership.cloud.devops.commons.utils.constant.ExternalCredConstants.ESO_SUPPORT;
import static org.qubership.cloud.devops.commons.utils.constant.ExternalCredConstants.VALS;
import static org.qubership.cloud.devops.commons.utils.constant.NamespaceConstants.SSL_SECRET;

@ApplicationScoped
public class ParametersCalculationServiceV2 {
    public static final Logger LOGGER = LoggerFactory.getLogger(ParametersCalculationServiceV2.class.getName());
    private final ParametersProcessor parametersProcessor;

    private final List<String> entities = Arrays.asList(SERVICES, CONFIGURATIONS, FRONTENDS, SMARTPLUG, CDN, SAMPLREPO);

    @Inject
    public ParametersCalculationServiceV2(ParametersProcessor parametersProcessor) {
        this.parametersProcessor = parametersProcessor;
    }

    public ParameterBundle getCliParameter(String tenantName, String cloudName, String namespaceName, String applicationName,
                                           DeployerInputs deployerInputs, String originalNamespace,
                                           CustomParameterDTO customParams, ExtCredEntities extCredEntities) {
        return getParameterBundle(tenantName, cloudName, namespaceName,
                applicationName, deployerInputs, originalNamespace,
                customParams, extCredEntities);
    }

    public ParameterBundle getCliE2EParameter(String tenantName, String cloudName, ExtCredEntities extCredEntities,
                                              Map<String, Object> customPipelineParams) {
        return getE2EParameterBundle(tenantName, cloudName, extCredEntities, customPipelineParams);
    }

    public ParameterBundle getCleanupParameterBundle(String tenantName, String cloudName, String namespaceName,
                                                     DeployerInputs deployerInputs, String originalNamespace,
                                                     ExtCredEntities extCredEntities) {
        Params parameters = parametersProcessor.processNamespaceParameters(tenantName,
                cloudName,
                namespaceName,
                deployerInputs,
                originalNamespace);


        ParameterBundle parameterBundle = ParameterBundle.builder().build();
        prepareSecureInsecureParams(parameters.getCleanupParams(), parameterBundle, ParameterType.CLEANUP, extCredEntities);
        return parameterBundle;
    }

    private ParameterBundle getParameterBundle(String tenantName, String cloudName, String namespaceName, String applicationName,
                                               DeployerInputs deployerInputs, String originalNamespace,
                                               CustomParameterDTO customParams, ExtCredEntities extCredEntities) {
        Params parameters = parametersProcessor.processAllParameters(tenantName,
                cloudName,
                namespaceName,
                applicationName,
                deployerInputs,
                originalNamespace);

        ParameterBundle parameterBundle = ParameterBundle.builder().build();
        if (MapUtils.isNotEmpty(parameters.getDeployParams()) && parameters.getDeployParams().containsKey(PER_SERVICE_DEPLOY_PARAMS)) {
            processPerServiceParams(parameters, parameterBundle);
        }
        boolean compactLayout = false;
        if (MapUtils.isNotEmpty(parameters.getDeployParams())) {
            Parameter deployContextLayout = parameters.getDeployParams().remove(DEPLOY_CONTEXT_LAYOUT);
            compactLayout = deployContextLayout != null && "compact".equals(deployContextLayout.getValue());
        }
        if (MapUtils.isNotEmpty(parameters.getDeployParams()) && parameters.getDeployParams().containsKey(DEPLOY_DESC)) {
            processDeploymentDescriptorParams(parameters, parameterBundle, compactLayout);
        }
        Map<String, Object> collisionCustomDeployParams = Collections.emptyMap();
        if (customParams != null && MapUtils.isNotEmpty(customParams.getAllParams())) {
            Map<String, Object> customDeployParamsObj = ParametersProcessor.convertParameterMapToObject(customParams.getDeployParams());
            Set<String> serviceNames = getServiceNames(parameters.getDeployParams());
            collisionCustomDeployParams = getCollisionParams(customDeployParamsObj, serviceNames);
            Map<String, Object> targetServiceParams = new LinkedHashMap<>();
            serviceNames.forEach(serviceName -> targetServiceParams.put(serviceName, new LinkedHashMap<>()));
            Map<String, Object> processedCustomDeployParams = buildParameterStructure(customDeployParamsObj,
                    targetServiceParams, collisionCustomDeployParams, null, true);
            parameterBundle.setCustomDeployParameters(processedCustomDeployParams);
            parameterBundle.setCustomTechParameters(ParametersProcessor.convertParameterMapToObject(customParams.getTechnicalParams()));
        }
        prepareSecureInsecureParams(parameters.getDeployParams(), parameterBundle, ParameterType.DEPLOY, extCredEntities);
        prepareSecureInsecureParams(parameters.getTechParams(), parameterBundle, ParameterType.TECHNICAL, extCredEntities);
        if (!collisionCustomDeployParams.isEmpty()) {
            parameterBundle.getCollisionSecureParameters().putAll(collisionCustomDeployParams);
        }
        return parameterBundle;
    }

    public Map<String, Object> getProcessedParameters(Map<String, String> parameters) {
        Map<String, Parameter> processedParameters = parametersProcessor.processParameters(parameters);
        return ParametersProcessor.convertParameterMapToObject(processedParameters);
    }

    private static void processPerServiceParams(Params parameters, ParameterBundle parameterBundle) {
        Parameter parameter = parameters.getDeployParams().get(PER_SERVICE_DEPLOY_PARAMS);
        if (parameter.getValue() == null) {
            parameters.getDeployParams().remove(PER_SERVICE_DEPLOY_PARAMS);
            parameterBundle.setPerServiceParams(new HashMap<>());
            return;
        }
        parameterBundle.setProcessPerServiceParams(true);
        Map<String, Object> perServiceParams = ParametersProcessor.convertParameterMapToObject((Map<String, Object>) parameter.getValue());

        parameterBundle.setPerServiceParams(perServiceParams);
        parameters.getDeployParams().remove(PER_SERVICE_DEPLOY_PARAMS);
    }

    private static void processDeploymentDescriptorParams(Params parameters, ParameterBundle parameterBundle, boolean compactLayout) {
        Parameter commParameter = parameters.getDeployParams().get(COMMON_DEPLOY_DESC);
        if (commParameter.getValue() == null) {
            parameters.getDeployParams().remove(COMMON_DEPLOY_DESC);
            parameters.getDeployParams().remove(DEPLOY_DESC);
            parameterBundle.setDeployDescParams(new HashMap<>());
            return;
        }
        Parameter parameter = parameters.getDeployParams().get(DEPLOY_DESC);
        if (parameter.getValue() == null) {
            parameters.getDeployParams().remove(DEPLOY_DESC);
        }
        Map<String, Object> finalDeployDescMap = new LinkedHashMap<>();
        Map<String, Object> deployDescParams = ParametersProcessor.convertParameterMapToObject((Map<String, Object>) parameter.getValue());


        Map<String, Object> commonParamMap = new LinkedHashMap<>();
        Map<String, Object> commonDepDescMap = ParametersProcessor.convertParameterMapToObject((Map<String, Object>) commParameter.getValue());
        commonDepDescMap.entrySet().stream().forEach(entry -> commonParamMap.putAll((Map<String, Object>) entry.getValue()));

        Map<String, Object> deployDescParamMap = new LinkedHashMap<>();
        deployDescParamMap.put("deployDescriptor", deployDescParams);

        if (compactLayout) {
            finalDeployDescMap.put("global", deployDescParamMap);
            deployDescParams.keySet().forEach(serviceName -> finalDeployDescMap.put(serviceName, commonParamMap));
            finalDeployDescMap.putAll(commonParamMap);
        } else {
            Map<String, Object> globalMap = new HashMap<>();
            globalMap.put("global", deployDescParamMap);
            globalMap.entrySet().stream().forEach(entry -> finalDeployDescMap.put(entry.getKey(), entry.getValue()));

            Map<String, Object> serviceParamsMap = new LinkedHashMap<>();
            commonParamMap.entrySet().stream().forEach(entry -> serviceParamsMap.put(entry.getKey(), entry.getValue()));
            serviceParamsMap.put("deployDescriptor", deployDescParamMap.get("deployDescriptor"));
            serviceParamsMap.put("global", finalDeployDescMap.get("global"));

            deployDescParamMap.entrySet().stream().forEach(entry -> finalDeployDescMap.put(entry.getKey(), entry.getValue()));
            deployDescParams.entrySet().stream().forEach(entry -> finalDeployDescMap.put(entry.getKey(), serviceParamsMap));
            commonParamMap.entrySet().stream().forEach(entry -> finalDeployDescMap.put(entry.getKey(), entry.getValue()));
        }


        parameterBundle.setDeployDescParams(finalDeployDescMap);
        parameters.getDeployParams().remove(DEPLOY_DESC);
        parameters.getDeployParams().remove(COMMON_DEPLOY_DESC);
    }

    private ParameterBundle getE2EParameterBundle(String tenantName, String cloudName, ExtCredEntities extCredEntities,
                                                  Map<String, Object> customPipelineParams) {
        Params parameters = parametersProcessor.processE2EParameters(tenantName, cloudName, null, null, null, null);
        ParameterBundle parameterBundle = ParameterBundle.builder().build();
        parameterBundle.setCustomPipelineParameters(customPipelineParams);
        prepareSecureInsecureParams(parameters.getE2eParams(), parameterBundle, ParameterType.E2E, extCredEntities);
        return parameterBundle;
    }

    public void prepareSecureInsecureParams(Map<String, Parameter> parameters, ParameterBundle parameterBundle
            , ParameterType parameterType, ExtCredEntities extCredEntities) {
        Map<String, Parameter> securedParams = new TreeMap<>();
        Map<String, Parameter> inSecuredParams = new TreeMap<>();
        if (MapUtils.isEmpty(parameters)
                && MapUtils.isEmpty(parameterBundle.getCustomTechParameters())
                && MapUtils.isEmpty(parameterBundle.getCustomPipelineParameters())) {
            LOGGER.debug("No Parameters found. Check if the input values are correct");
            return;
        }

        if (parameterType == ParameterType.TECHNICAL) {
            rejectRuntimeCredentials(parameters);
        }

        if (extCredEntities.isExternalOnly) {
            prepareExternalCredentialContext(parameters, parameterType, extCredEntities);
        }

        filterSecuredParams(parameters, securedParams, inSecuredParams, parameterType, extCredEntities);
        Map<String, Object> finalSecuredParams = ParametersProcessor.convertParameterMapToObject(securedParams);
        Map<String, Object> inSecuredParamsAsObject = ParametersProcessor.convertParameterMapToObject(inSecuredParams);
        if (parameterType == ParameterType.E2E) {
            ParameterUtils.mergeCustomIntoSecured(inSecuredParamsAsObject, finalSecuredParams,
                    parameterBundle.getCustomPipelineParameters());
            parameterBundle.setSecuredE2eParams(new TreeMap<>(finalSecuredParams));
            parameterBundle.setE2eParams(inSecuredParamsAsObject);
        } else if (parameterType == ParameterType.DEPLOY) {
            handleDeployParameters(parameterBundle, finalSecuredParams, inSecuredParamsAsObject, extCredEntities);
        } else if (parameterType == ParameterType.TECHNICAL) {
            if (MapUtils.isNotEmpty(parameterBundle.getCustomTechParameters())) {
                inSecuredParamsAsObject.putAll(parameterBundle.getCustomTechParameters());
            }
            parameterBundle.setConfigServerParams(inSecuredParamsAsObject);
        } else if (parameterType == ParameterType.CLEANUP) {
            finalSecuredParams.put(K8S_TOKEN, inSecuredParamsAsObject.remove(K8S_TOKEN));
            parameterBundle.setCleanupSecureParameters(finalSecuredParams);
            parameterBundle.setCleanupParameters(inSecuredParamsAsObject);
        }
    }

    private void handleDeployParameters(ParameterBundle parameterBundle, Map<String, Object> finalSecuredParams, Map<String, Object> inSecuredParamsAsObject, ExtCredEntities extCredEntities) {
        Object appChartName = inSecuredParamsAsObject.get(APPR_CHART_NAME);
        parameterBundle.setAppChartName(appChartName != null ? appChartName.toString() : "");
        inSecuredParamsAsObject.remove(APPR_CHART_NAME); //remove app chart name from parameters once after the usage

        Map<String, Object> deployCollisionParams = getCollisionParams(inSecuredParamsAsObject);
        Map<String, Object> securedCollisionParams = getCollisionParams(finalSecuredParams);
        parameterBundle.setCollisionDeployParameters(deployCollisionParams);
        parameterBundle.setCollisionSecureParameters(securedCollisionParams);

        inSecuredParamsAsObject.remove(ESO_SUPPORT);

        copyParams(finalSecuredParams, inSecuredParamsAsObject);
        prepareBundleParameters(finalSecuredParams, inSecuredParamsAsObject);
        Map<String, Object> finalInsecureParams = prepareFinalParams(inSecuredParamsAsObject, parameterBundle.isProcessPerServiceParams(),
                deployCollisionParams);
        Map<String, Object> finalSecParams = prepareFinalParams(finalSecuredParams, true, securedCollisionParams);
        parameterBundle.setSecuredDeployParams(finalSecParams);
        parameterBundle.setDeployParams(finalInsecureParams);
    }

    private void prepareBundleParameters(Map<String, Object> finalSecParams, Map<String, Object> finalInsecureParams) {
        if (finalInsecureParams.containsKey(DEFAULT_SSL_CERTIFICATES_BUNDLE)) {
            Object defaultSslCertificatesBundle = finalInsecureParams.get(DEFAULT_SSL_CERTIFICATES_BUNDLE);
            finalSecParams.put(SSL_SECRET_VALUE, defaultSslCertificatesBundle);
            finalSecParams.put(CA_BUNDLE_CERTIFICATE, defaultSslCertificatesBundle);
            if (ObjectUtils.isNotEmpty(defaultSslCertificatesBundle)) {
                finalInsecureParams.put(CERTIFICATE_BUNDLE_MD_5_SUM,
                        DigestUtils.md5Hex(DigestUtils.getMd5Digest().digest(defaultSslCertificatesBundle.toString().getBytes(StandardCharsets.UTF_8))));
            }
        }
        if (!finalInsecureParams.containsKey(SSL_SECRET)) {
            finalInsecureParams.put(SSL_SECRET, "defaultsslcertificate");
        }
    }

    private void copyParams(Map<String, Object> finalSecParams, Map<String, Object> finalInsecureParams) {
        SECURED_KEYS.stream()
                .filter(finalInsecureParams::containsKey)
                .forEach(key -> {
                    finalSecParams.put(key, finalInsecureParams.get(key));
                    finalInsecureParams.remove(key);
                });
    }

    private Map<String, Object> getCollisionParams(Map<String, Object> parameters) {
        Map<String, Object> serviceMap =
                (Map<String, Object>) parameters.getOrDefault(SERVICES, Collections.emptyMap());
        return getCollisionParams(parameters, serviceMap.keySet());
    }

    private Map<String, Object> getCollisionParams(Map<String, Object> parameters, Set<String> serviceNames) {
        Map<String, Object> collisionParams = new LinkedHashMap<>();
        Set<String> keysToRemove = new HashSet<>();
        parameters.forEach((key, value) -> {
            if (serviceNames.contains(key) && !entities.contains(key)) {
                collisionParams.put(key, value);
                keysToRemove.add(key);
            }
        });
        keysToRemove.forEach(parameters::remove);
        return collisionParams;
    }

    private Map<String, Object> prepareFinalParams(Map<String, Object> parameters,
                                                   boolean processPerServiceParams,
                                                   Map<String, Object> collisionParams) {
        Map<String, Object> workingParams = new LinkedHashMap<>(parameters);
        Map<String, Object> serviceParams = new LinkedHashMap<>();

        entities.stream()
                .map(key -> (Map<String, Object>) workingParams.remove(key))
                .filter(Objects::nonNull)
                .forEach(serviceParams::putAll);
        Map<String, Object> collidingImageParams = MapUtils.emptyIfNull(
                (Map<String, Object>) workingParams.remove(COLLIDING_IMAGE_DEPLOY_PARAMS));
        return buildParameterStructure(workingParams, serviceParams, collisionParams, collidingImageParams, processPerServiceParams);
    }

    private Map<String, Object> buildParameterStructure(Map<String, Object> globalParams,
                                                        Map<String, Object> serviceParams,
                                                        Map<String, Object> collisionParams,
                                                        Map<String, Object> collidingImageParams,
                                                        boolean processPerServiceParams) {
        Map<String, Object> orderedMap = new LinkedHashMap<>();
        Map<String, Object> processedServiceMap = new LinkedHashMap<>();

        Map<String, Object> sortedGlobalMap = new TreeMap<>(MapUtils.emptyIfNull(globalParams));
        orderedMap.putAll(sortedGlobalMap);
        if (globalParams != null && !globalParams.isEmpty()) {
            if (collisionParams != null && !collisionParams.isEmpty()) {
                sortedGlobalMap.putAll(collisionParams);
            }
            if (collidingImageParams != null && !collidingImageParams.isEmpty()) {
                sortedGlobalMap.putAll(collidingImageParams);
            }
            orderedMap.put("global", sortedGlobalMap);
        }

        if (serviceParams != null) {
            serviceParams.forEach((key, value) -> {
                if (value instanceof Map) {
                    if (processPerServiceParams) {
                        processedServiceMap.put(key, sortedGlobalMap);
                    } else {
                        Map<String, Object> valueMap = new LinkedHashMap<>((Map<String, Object>) value);
                        valueMap.put("!merge", sortedGlobalMap);
                        processedServiceMap.put(key, new TreeMap<>(valueMap));
                    }
                }
            });
        }

        orderedMap.putAll(processedServiceMap);
        return orderedMap;
    }

    private void filterSecuredParams(Map<String, Parameter> map, Map<String, Parameter> securedParams, Map<String, Parameter> inSecuredParams, ParameterType parameterType, ExtCredEntities extCredEntities) {
        ParameterUtils.splitBySecure(map, securedParams, inSecuredParams, extCredEntities);
        for (Map.Entry<String, Parameter> entry : map.entrySet()) {
            if (parameterType == ParameterType.DEPLOY && entities.contains(entry.getKey())) {
                securedParams.put(entry.getKey(), entry.getValue());
            }
            if (entities.contains(entry.getKey())) {
                inSecuredParams.put(entry.getKey(), entry.getValue());
            }
        }
    }

    private void rejectRuntimeCredentials(Map<String, Parameter> parameters) {
        List<String> credentialKeys = RuntimeCredentialScanner.findInResolved(parameters);
        if (!credentialKeys.isEmpty()) {
            throw new IllegalArgumentException(
                    String.format(RUNTIME_TECHNICAL_PARAMS_CREDENTIALS, String.join(", ", credentialKeys)));
        }
    }

    private void prepareExternalCredentialContext(Map<String, Parameter> parameters, ParameterType parameterType, ExtCredEntities extCredEntities) {
        extCredEntities.setParameterType(parameterType.toString());
        switch (parameterType) {
            case DEPLOY:
                String refShape = ExternalCredUtils.resolveReferenceShape(parameters.get(ExternalCredConstants.SECRET_FLOW), parameters.get(ESO_SUPPORT));
                extCredEntities.setRefShape(refShape);
                break;
            case E2E:
                extCredEntities.setRefShape(VALS);
                break;
            default:
                break;
        }
    }

    private Set<String> getServiceNames(Map<String, Parameter> deployParams) {
        Parameter servicesParameter = deployParams.get(SERVICES);

        if (servicesParameter == null || !(servicesParameter.getValue() instanceof Map)) {
            return Collections.emptySet();
        }

        return ((Map<String, Object>) servicesParameter.getValue()).keySet();
    }
}
