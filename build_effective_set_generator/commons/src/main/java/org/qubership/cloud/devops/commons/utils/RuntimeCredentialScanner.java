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

package org.qubership.cloud.devops.commons.utils;

import lombok.experimental.UtilityClass;
import org.qubership.cloud.devops.commons.utils.extcreds.ExternalCredUtils;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.qubership.cloud.devops.commons.utils.constant.ParametersConstants.*;

/**
 * Finds the keys of runtime parameters that carry a credential: a value resolved through a credential macro
 * ({@code creds.get}) or a Credential Reference ({@code $type: credRef}). The result holds key paths, with the
 * object where each resolved parameter is defined, never values, so it is safe to put in an error message.
 */
@UtilityClass
public class RuntimeCredentialScanner {

    private static final String CREDS_GET = "creds.get(";
    private static final String TYPE_KEY = "$type";
    private static final String CRED_REF = "credRef";
    // Labels by origin kind. The arguments of an origin are tenant, cloud, and so on, see ParametersConstants.
    private static final Map<String, String> ORIGIN_LABELS = Map.of(
            originKind(TENANT_CONFIG_SERVER_ORIGIN), "the Tenant",
            originKind(CLOUD_CONFIG_SERVER_ORIGIN), "the Cloud",
            originKind(CLOUD_APP_CONFIG_SERVER_ORIGIN), "the Cloud for application %3$s",
            originKind(NS_CONFIG_SERVER_ORIGIN), "the Namespace",
            originKind(NS_APP_CONFIG_SERVER_ORIGIN), "the Application",
            originKind(PARAMETER_SET_ORIGIN), "ParameterSet %1$s",
            originKind(PARAMETER_SET_APP_ORIGIN), "ParameterSet %1$s",
            originKind(CLOUD_PARAMETER_SET_APP_ORIGIN), "ParameterSet %3$s");

    /**
     * Scans resolved parameters. A value is a credential when its {@link Parameter} is secured, which is how a
     * {@code creds.get} result and every value built from one are marked, or when it is a {@code credRef} map.
     * Each key is followed by the object where its top-level parameter is defined, in the terms of the Environment
     * Instance, such as {@code , from the Application} or {@code , from ParameterSet db-params}, when that is known.
     */
    public static List<String> findInResolved(Map<String, Parameter> params) {
        List<String> keys = new ArrayList<>();
        if (params != null) {
            params.forEach((key, param) -> {
                List<String> found = new ArrayList<>();
                scanResolved(key, param, found);
                String source = describeOrigin(param.getOrigin());
                found.forEach(path -> keys.add(source == null ? path : path + ", from " + source));
            });
        }
        return keys;
    }

    /**
     * Scans raw values that no macro processing has touched, such as Custom Params. A value is a credential when
     * it is a string that contains {@code creds.get(}, or a map whose {@code $type} is {@code credRef}.
     */
    public static List<String> findInRaw(String prefix, Map<String, Object> values) {
        List<String> keys = new ArrayList<>();
        if (values != null) {
            values.forEach((key, value) -> scanRaw(join(prefix, key), value, keys));
        }
        return keys;
    }

    /**
     * Formats keys as a list, one key per line, for an error message.
     */
    public static String asList(List<String> keys) {
        return "  - " + String.join(System.lineSeparator() + "  - ", keys);
    }

    /**
     * Turns an internal origin, such as {@code Env/Namespace/App/config-server: tenant/cloud/ns/app}, into the object
     * a user edits. Returns {@code null} for an origin that is unknown here.
     */
    private static String describeOrigin(String origin) {
        int colon = origin == null ? -1 : origin.indexOf(':');
        String label = colon < 0 ? null : ORIGIN_LABELS.get(origin.substring(0, colon));
        return label == null ? null : String.format(label, (Object[]) origin.substring(colon + 1).trim().split("/"));
    }

    private static String originKind(String originFormat) {
        return originFormat.substring(0, originFormat.indexOf(':'));
    }

    private static void scanResolved(String path, Parameter param, List<String> keys) {
        if (param.isSecured()) {
            keys.add(path);
            return;
        }
        scanResolvedValue(path, param.getValue(), keys);
    }

    private static void scanResolvedValue(String path, Object value, List<String> keys) {
        if (value instanceof Map<?, ?> map) {
            Map<String, Parameter> childParams = (Map<String, Parameter>) map;
            if (ExternalCredUtils.isExternalCred(childParams)) {
                keys.add(path);
                return;
            }
            childParams.forEach((key, child) -> scanResolved(path + "." + key, child, keys));
        } else if (value instanceof List<?> list) {
            for (int i = 0; i < list.size(); i++) {
                scanResolved(path + "[" + i + "]", (Parameter) list.get(i), keys);
            }
        }
    }

    private static void scanRaw(String path, Object value, List<String> keys) {
        if (value instanceof String text) {
            if (text.contains(CREDS_GET)) {
                keys.add(path);
            }
        } else if (value instanceof Map<?, ?> map) {
            if (CRED_REF.equals(map.get(TYPE_KEY))) {
                keys.add(path);
                return;
            }
            map.forEach((key, child) -> scanRaw(path + "." + key, child, keys));
        } else if (value instanceof List<?> list) {
            for (int i = 0; i < list.size(); i++) {
                scanRaw(path + "[" + i + "]", list.get(i), keys);
            }
        }
    }

    private static String join(String prefix, Object key) {
        return prefix == null || prefix.isEmpty() ? String.valueOf(key) : prefix + "." + key;
    }
}
