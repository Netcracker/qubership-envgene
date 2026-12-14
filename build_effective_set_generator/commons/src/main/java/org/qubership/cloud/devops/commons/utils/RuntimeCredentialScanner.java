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

/**
 * Finds the keys of runtime parameters that carry a credential: a value resolved through a credential macro
 * ({@code creds.get}) or a Credential Reference ({@code $type: credRef}). The result holds key paths only, never
 * values, so it is safe to put in an error message.
 */
@UtilityClass
public class RuntimeCredentialScanner {

    private static final String CREDS_GET = "creds.get(";
    private static final String TYPE_KEY = "$type";
    private static final String CRED_REF = "credRef";

    /**
     * Scans resolved parameters. A value is a credential when its {@link Parameter} is secured, which is how a
     * {@code creds.get} result and every value built from one are marked, or when it is a {@code credRef} map.
     */
    public static List<String> findInResolved(Map<String, Parameter> params) {
        List<String> keys = new ArrayList<>();
        if (params != null) {
            params.forEach((key, param) -> scanResolved(key, param, keys));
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

    private static void scanResolved(String path, Object node, List<String> keys) {
        if (node instanceof Parameter param) {
            if (param.isSecured()) {
                keys.add(path);
                return;
            }
            scanResolvedValue(path, param.getValue(), keys);
            return;
        }
        scanResolvedValue(path, node, keys);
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
                scanResolved(path + "[" + i + "]", list.get(i), keys);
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
