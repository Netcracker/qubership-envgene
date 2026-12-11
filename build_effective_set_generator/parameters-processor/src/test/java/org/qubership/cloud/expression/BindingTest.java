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

package org.qubership.cloud.expression;

import static org.junit.Assert.assertThrows;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.when;

import com.sun.net.httpserver.HttpServer;
import org.qubership.cloud.BindingBaseTest;
import org.qubership.cloud.devops.commons.Injector;
import org.qubership.cloud.devops.commons.pojo.bg.BgDomainEntityDTO;
import org.qubership.cloud.devops.commons.pojo.clouds.model.Cloud;
import org.qubership.cloud.devops.commons.pojo.clouds.model.Consul;
import org.qubership.cloud.devops.commons.pojo.clouds.model.Vault;
import org.qubership.cloud.devops.commons.pojo.credentials.model.SecretCredentials;
import org.qubership.cloud.devops.commons.pojo.credentials.model.VaultAppRoleCredentials;
import org.qubership.cloud.devops.commons.utils.CredentialUtils;
import org.qubership.cloud.devops.commons.utils.Parameter;
import org.qubership.cloud.parameters.processor.ParametersProcessor;
import org.qubership.cloud.parameters.processor.dto.DeployerInputs;
import org.qubership.cloud.parameters.processor.exceptions.ExpressionLanguageException;
import org.qubership.cloud.parameters.processor.expression.ExpressionLanguage;
import org.qubership.cloud.parameters.processor.expression.binding.Binding;
import org.qubership.cloud.parameters.processor.expression.binding.CloudMap;
import org.qubership.cloud.parameters.processor.expression.binding.NamespaceMap;

import org.junit.jupiter.api.Test;

import java.io.Serializable;
import java.lang.reflect.InvocationTargetException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

public class BindingTest extends BindingBaseTest implements Serializable {

    public BindingTest() {
    }

    @Test
    public void init_ESCAPE_SEQUENCE_true() throws NoSuchMethodException, InstantiationException, IllegalAccessException, IllegalArgumentException, InvocationTargetException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("ESCAPE_SEQUENCE", "true");
                    }
                });
                put("cloudParams", new HashMap<String, String>() {
                    {
                        put("yaml", "'a: a'");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        assertTrue(binding.get("tenant").get("cloud").get("yaml").getValue() instanceof Map);
    }


    @Test
    public void init_UsernamePassword() throws NoSuchMethodException, InstantiationException, IllegalAccessException, IllegalArgumentException, InvocationTargetException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("#creds{USERNAME,PASSWORD}", "credId");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        assertEquals("username", binding.get("tenant").get("USERNAME").getValue());
        assertEquals("pa$$word", binding.get("tenant").get("PASSWORD").getValue());
    }

    @Test
    public void init_NSUsernamePassword() throws NoSuchMethodException, InstantiationException, IllegalAccessException, IllegalArgumentException, InvocationTargetException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("#credsns{USERNAME,PASSWORD}", "credId");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        assertEquals("username", binding.get("tenant").get("USERNAME").getValue());
        assertEquals("pa$$word", binding.get("tenant").get("PASSWORD").getValue());
    }

    @Test
    public void init_CLUsernamePassword() throws NoSuchMethodException, InstantiationException, IllegalAccessException, IllegalArgumentException, InvocationTargetException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("#credscl{USERNAME,PASSWORD}", "credId");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        assertEquals("username", binding.get("tenant").get("USERNAME").getValue());
        assertEquals("pa$$word", binding.get("tenant").get("PASSWORD").getValue());
    }

    @Test
    public void EscapeSequenceProcessingTest() throws IllegalArgumentException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("param", "first second third");
                        put("param2", "${param.split(' ')[1]}");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);

        Map<String, Object> map = ParametersProcessor.convertParameterMapToObject(new ExpressionLanguage(binding).processDeployment());
        assertEquals("second", map.get("param2"));
    }

    @Test
    public void expressionLanguageExceptionTest() throws IllegalArgumentException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("param", "first second third");
                        put("param2", "$param.split(\" \")[1]");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        ExpressionLanguageException exception = assertThrows(ExpressionLanguageException.class,
                () -> new ExpressionLanguage(binding).processDeployment());
        assertTrue(exception.getMessage().contains("Could not process expression for parameter param2"));
    }

    @Test
    public void groovyFallbackTest() throws IllegalArgumentException, SecurityException {
        Map<String, Object> params = new HashMap() {
            {
                put("tenantParams", new HashMap<String, String>() {
                    {
                        put("param", "first second third");
                        put("param2", "${param instanceof String}");
                    }
                });
            }
        };

        Binding binding = setupBinding(params);
        new ExpressionLanguage(binding).processDeployment();
    }

    @Test
    public void sslCertificateFromDeployerInputIsSecure() {
        Map<String, Object> params = new HashMap<>();
        params.put("tenantParams", Collections.emptyMap());
        params.put("nsParams", Collections.emptyMap());
        params.put("cloudApiUrl", "https://cloud.example.org");
        setupBinding(params);

        CredentialUtils credentialUtils = Injector.getInstance().getCredentialUtils();
        when(credentialUtils.getCredentialsById("ssl-cert"))
                .thenReturn(new SecretCredentials("certificate-placeholder"));

        Binding binding = new Binding(DeployerInputs.builder().secretId("ssl-cert").build())
                .init("tenant", "cloud", "namespace", "application", "namespace");
        Parameter sslSecret = new ExpressionLanguage(binding).processDeployment().get("SSL_SECRET_VALUE");

        assertEquals("certificate-placeholder", sslSecret.getValue());
        assertTrue(sslSecret.isSecured());
    }

    @Test
    public void unsupportedCloudCredentialTypesAreSecured() {
        Binding binding = setupBindingWithCloudApi();
        Cloud cloud = cloud();
        cloud.setVault(Vault.builder().enable(true).credId("vault-cred").build());
        cloud.setConsul(Consul.builder().enabled(true).tokenSecret("consul-cred").build());

        Map<String, Parameter> cloudParams = cloudParams(binding);

        assertSecured(cloudParams.get("VAULT_TOKEN"));
        assertSecured(cloudParams.get("CONSUL_ADMIN_TOKEN"));
    }

    @Test
    public void vaultAppRoleLoginFailureIsSecured() {
        Binding binding = setupBindingWithCloudApi();
        cloud().setVault(Vault.builder().enable(true).credId("vault-cred")
                .vaultUrl("http://127.0.0.1:1").build());

        CredentialUtils credentialUtils = Injector.getInstance().getCredentialUtils();
        when(credentialUtils.getCredentialsById("vault-cred"))
                .thenReturn(new VaultAppRoleCredentials("role", "secret", "approle", ""));

        Parameter vaultToken = cloudParams(binding).get("VAULT_TOKEN");

        assertEquals("", vaultToken.getValue());
        assertTrue(vaultToken.isSecured());
    }

    @Test
    public void vaultAppRoleTokenIsSecured() throws Exception {
        HttpServer vault = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        vault.createContext("/v1/auth/approle/login", exchange -> {
            byte[] response = ("{\"renewable\":false,\"auth\":{\"client_token\":\"vault-token\","
                    + "\"lease_duration\":3600,\"renewable\":false,\"policies\":[\"default\"]}}"
            ).getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, response.length);
            exchange.getResponseBody().write(response);
            exchange.close();
        });
        vault.start();
        try {
            Binding binding = setupBindingWithCloudApi();
            cloud().setVault(Vault.builder().enable(true).credId("vault-cred")
                    .vaultUrl("http://127.0.0.1:" + vault.getAddress().getPort()).build());

            CredentialUtils credentialUtils = Injector.getInstance().getCredentialUtils();
            when(credentialUtils.getCredentialsById("vault-cred"))
                    .thenReturn(new VaultAppRoleCredentials("role", "secret", "approle", ""));

            Parameter vaultToken = cloudParams(binding).get("VAULT_TOKEN");

            assertEquals("vault-token", vaultToken.getValue());
            assertTrue(vaultToken.isSecured());
        } finally {
            vault.stop(0);
        }
    }

    @Test
    public void bgControllerDefaultCredentialsAreSecured() {
        Binding binding = setupBindingWithCloudApi();
        BgDomainEntityDTO.NamespaceDTO origin = new BgDomainEntityDTO.NamespaceDTO();
        origin.setName("origin");
        BgDomainEntityDTO.NamespaceDTO peer = new BgDomainEntityDTO.NamespaceDTO();
        peer.setName("peer");
        BgDomainEntityDTO.NamespaceDTO controller = new BgDomainEntityDTO.NamespaceDTO();
        controller.setName("namespace");
        when(Injector.getInstance().getInputDataService().getBGDomainData()).thenReturn(
                BgDomainEntityDTO.builder().name("bg-domain").originNamespace(origin)
                        .peerNamespace(peer).controllerNamespace(controller).build());

        Map<String, Parameter> namespaceParams = new NamespaceMap(
                "tenant", "cloud", "namespace", "application", binding, "namespace").getMap("namespace");

        assertEquals("bgoperator", namespaceParams.get("BG_CONTROLLER_LOGIN").getValue());
        assertEquals("F21wuZNRpw", namespaceParams.get("BG_CONTROLLER_PASSWORD").getValue());
        assertTrue(namespaceParams.get("BG_CONTROLLER_LOGIN").isSecured());
        assertTrue(namespaceParams.get("BG_CONTROLLER_PASSWORD").isSecured());
    }

    private Binding setupBindingWithCloudApi() {
        Map<String, Object> params = new HashMap<>();
        params.put("tenantParams", Collections.emptyMap());
        params.put("nsParams", Collections.emptyMap());
        params.put("cloudApiUrl", "cloud.example.org");
        return setupBinding(params);
    }

    private Cloud cloud() {
        return Injector.getInstance().getCloudConfigurationService().getCloudByTenant("tenant", "cloud");
    }

    private Map<String, Parameter> cloudParams(Binding binding) {
        return new CloudMap("tenant", "cloud", "namespace", "application", binding, "namespace").getMap("cloud");
    }

    private void assertSecured(Parameter parameter) {
        assertEquals("", parameter.getValue());
        assertTrue(parameter.isSecured());
    }
}
