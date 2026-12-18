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

package org.qubership.cloud.parameters.processor.expression.binding;

import org.qubership.cloud.devops.commons.utils.constant.ParametersConstants;
import org.qubership.cloud.devops.commons.Injector;
import org.qubership.cloud.devops.commons.pojo.applications.model.Application;
import org.qubership.cloud.devops.commons.service.interfaces.ApplicationService;
import org.qubership.cloud.devops.commons.utils.Parameter;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

public class ApplicationMap extends DynamicMap {

    private String namespace;
    private final Set<String> missingApplications = new HashSet<>();

    public ApplicationMap(String defaultApp, Binding binding, String namespace) {
        super(defaultApp, binding);
        this.namespace = namespace;
    }

    public Set<String> getMissingApplications() {
        return missingApplications;
    }

    @Override
    public Map<String, Parameter> getMap(String key) {

        Application config = Injector.getInstance().getDi().get(ApplicationService.class).getByName(key, namespace);
        if (config != null) {
            Map<String, Parameter> map = new EscapeMap(config.getParams(), binding, String.format(ParametersConstants.APP_ORIGIN, key));
            maps.put(key, map);
            return map;
        }
        missingApplications.add(key);
        return null;
    }

}
