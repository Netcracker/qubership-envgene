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

package org.qubership.cloud.devops.commons.exceptions;

import java.util.ArrayDeque;
import java.util.Deque;

public class UnsupportedCredentialsTypeException extends RuntimeException {

    private static final long serialVersionUID = -7018432368741669934L;

    private final Deque<String> keyPath = new ArrayDeque<>();

    public UnsupportedCredentialsTypeException(String message) {
        super(message);
    }

    public UnsupportedCredentialsTypeException(String message, Throwable cause) {
        super(message, cause);
    }

    public UnsupportedCredentialsTypeException(Throwable cause) {
        super(cause);
    }

    public UnsupportedCredentialsTypeException() {
    }

    /**
     * Adds the key of the enclosing parameter in front of the key path, so the message names the parameter that
     * failed. The message never holds the parameter value.
     */
    public UnsupportedCredentialsTypeException withParentKey(String key) {
        keyPath.addFirst(key);
        return this;
    }

    @Override
    public String getMessage() {
        return keyPath.isEmpty() ? super.getMessage()
                : "Failed to resolve parameter " + String.join(".", keyPath) + ": " + super.getMessage();
    }
}
