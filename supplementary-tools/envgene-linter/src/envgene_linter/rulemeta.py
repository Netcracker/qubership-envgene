from __future__ import annotations

from dataclasses import dataclass

from .model import Action, IssueType


@dataclass(frozen=True)
class RuleMeta:
    id: str
    description: str
    default_issue_type: IssueType
    default_action: Action
    explanation: str


RULES: dict[str, RuleMeta] = {
    "TPL-4": RuleMeta(
        "TPL-4",
        "Protect potentially optional Jinja references",
        IssueType.INFORMATION,
        Action.REVIEW,
        "A template reference that can be absent needs presence protection, such as a default filter or a presence test. "
        "Without that protection, a missing value can fail generation. "
        "The finding means the check did not recognize protection, not that generation always fails.",
    ),
    "TPL-6": RuleMeta(
        "TPL-6",
        "Keep template logic small",
        IssueType.WARNING,
        Action.FIX,
        "Keep template logic small. "
        "Use conditions and a loop only over a dynamic list. "
        "Do not use macro, include, import, extends, or block. "
        "A loop over a literal list, or another statement outside that small set, is a finding.",
    ),
    "TPL-11": RuleMeta(
        "TPL-11",
        "No hardcoded derivable values",
        IssueType.WARNING,
        Action.FIX,
        "Do not write a literal for a value EnvGene already derives, such as an environment name, a cluster host, or a Cloud Passport service address. "
        "On a template, read that value from the generation context. "
        "On an instance, a copied deploy value points at the matching calculator macro. "
        "A ParameterSet shared by environments that do not share that value keeps the literal.",
    ),
    "TPL-1": RuleMeta(
        "TPL-1",
        "Jinja lives only in .j2 templates",
        IssueType.ERROR,
        Action.FIX,
        "Jinja belongs in a .j2 file, including a .j2 file in an instance repository. "
        "A .yml or .yaml file stays free of Jinja. "
        "When a YAML file contains Jinja, rename it to .yml.j2 or .yaml.j2. "
        "An expression that may belong to Helm or another renderer stays for review.",
    ),
    "VAL-4": RuleMeta(
        "VAL-4",
        "Complex values are native YAML",
        IssueType.WARNING,
        Action.REVIEW,
        "Author a map or a list as native YAML. "
        "A JSON string, or a YAML block scalar that encodes a collection, does not merge per key and is hard to compare in a diff. "
        "Change the value to native YAML only when the consumer accepts a structured value.",
    ),
    "PLACE-1": RuleMeta(
        "PLACE-1",
        "Same value belongs on a higher layer",
        IssueType.WARNING,
        Action.FIX,
        "Define a parameter at the highest layer where the same value holds for every consumer of that layer. "
        "When two or more environments or clusters author the same value on their own, move that value to the shared layer. "
        "Keep a lower-layer value only when it is a genuine difference.",
    ),
    "PLACE-2": RuleMeta(
        "PLACE-2",
        "Higher layer restates a lower-layer value",
        IssueType.WARNING,
        Action.FIX,
        "Override only the keys whose values differ from the layer below. "
        "A key that already matches the lower layer can be removed when every known consumer keeps the same result. "
        "A matching value alone does not prove that the removal is safe.",
    ),
    "PLACE-3": RuleMeta(
        "PLACE-3",
        "Cloud Passport keys and files are misplaced",
        IssueType.WARNING,
        Action.FIX,
        "A selected Cloud Passport belongs at the cluster layer. "
        "A passport stored on an environment, or at the repository layer, is misplaced. "
        "Keys that belong in the passport and appear in a ParameterSet are reported by PLACE-4.",
    ),
    "PLACE-4": RuleMeta(
        "PLACE-4",
        "Cloud Passport keys do not belong in ParameterSets",
        IssueType.WARNING,
        Action.FIX,
        "A key that belongs to the Cloud Passport contract is authored in the passport. "
        "The same key in a connected ParameterSet is misplaced. "
        "Move that key to the passport the environment uses.",
    ),
    "PLACE-6": RuleMeta(
        "PLACE-6",
        "Pipeline ParameterSets bind to the Cloud",
        IssueType.WARNING,
        Action.FIX,
        "A pipeline ParameterSet binds to the Cloud only. "
        "The file may sit at the environment, cluster, or repository layer. "
        "A binding keyed by a namespace or another target is a finding.",
    ),
    "PLACE-7": RuleMeta(
        "PLACE-7",
        "One category per ParameterSet",
        IssueType.WARNING,
        Action.FIX,
        "A connected ParameterSet reference belongs to one category in an environment. "
        "Listing the same set in deploy, pipeline, and runtime arrays copies its parameters into more than one context. "
        "Reusing the reference inside one category is allowed.",
    ),
    "PLACE-8": RuleMeta(
        "PLACE-8",
        "Referenced or used entities are empty",
        IssueType.INFORMATION,
        Action.REVIEW,
        "A ParameterSet, Resource Profile Override, or credentials file that a binding or the generator uses should not be empty. "
        "An empty connected file ships nothing. "
        "Review whether the empty slot is intentional before you remove the file.",
    ),
    "PLACE-9": RuleMeta(
        "PLACE-9",
        "One Cloud Passport per cluster",
        IssueType.WARNING,
        Action.FIX,
        "A consuming cluster uses at most one default Cloud Passport and at most one infra passport. "
        "Keep the passport and its credentials file in the cluster cloud-passport directory. "
        "More than one resolvable passport on an environment path is ambiguous. "
        "EnvGene selects a passport by name and does not merge two passports.",
    ),
    "PLACE-10": RuleMeta(
        "PLACE-10",
        "Entities belong in their type directories",
        IssueType.WARNING,
        Action.FIX,
        "An authored entity lives in the directory its type defines. "
        "A ParameterSet belongs in parameters, a Resource Profile Override in resource_profiles, "
        "a Shared Template Variable in shared-template-variables, shared credentials in credentials, "
        "and the Cloud Passport in cloud-passport. "
        "A Shared Template Variable found in another lookup location needs a review before you move it.",
    ),
    "PLACE-12": RuleMeta(
        "PLACE-12",
        "Repeated values may be shared template defaults",
        IssueType.INFORMATION,
        Action.REVIEW,
        "Equal ParameterSet values in at least two environments that use the same template may belong in the Template repository as a shared default. "
        "Those environments share the template name and the artifact name. "
        "A shared value is a candidate for review. "
        "Confirm that the value belongs to the template before you move it, and keep an instance value that intentionally differs.",
    ),
    "PLACE-13": RuleMeta(
        "PLACE-13",
        "A deploy parameter stays where every reached application accepts it",
        IssueType.WARNING,
        Action.FIX,
        "A deploy parameter must sit where every application that receives it accepts the key. "
        "A value bound to the Cloud or a Namespace reaches every application in that scope. "
        "When only some of them accept the key, set it under applications for those applications. "
        "Do not set the key when none of them accept it.",
    ),
    "SEC-1": RuleMeta(
        "SEC-1",
        "No literal secrets in parameters",
        IssueType.WARNING,
        Action.FIX,
        "A secret does not appear as a literal parameter value. "
        "Store the secret in a Credential and reference that Credential from the parameter. "
        "This check flags a literal whose parameter name ends with a secret suffix such as password, token, or api_key. "
        "It does not inspect every value that might be a secret.",
    ),
    "SEC-3": RuleMeta(
        "SEC-3",
        "No credentials in runtime parameters",
        IssueType.WARNING,
        Action.FIX,
        "A runtime parameter must not hold a Credential reference. "
        "Runtime parameters are applied through Consul, which keeps them in plaintext. "
        "Keep the secret in a deployment parameter and reference the Credential there.",
    ),
    "SEC-4": RuleMeta(
        "SEC-4",
        "Credential pairs reference the same ID",
        IssueType.INFORMATION,
        Action.REVIEW,
        "A recognized user and password pair should reference the same Credential ID when the consumer expects one credential. "
        "Different IDs stay for review, because the split can be intentional. "
        "Matching IDs do not prove that the Credential exists or has the required fields.",
    ),
    "SEC-5": RuleMeta(
        "SEC-5",
        "Review protection of connected secrets",
        IssueType.INFORMATION,
        Action.REVIEW,
        "Connected secret values and Credential files should be protected. "
        "A literal username in a username-and-password Credential is a finding. "
        "Other literal secret candidates, unsupported encryption, and sources the check cannot establish stay for review. "
        "The check does not decrypt values or read a secret store.",
    ),
    "INT-2": RuleMeta(
        "INT-2",
        "Every reference resolves",
        IssueType.WARNING,
        Action.FIX,
        "A Credential, ParameterSet, Resource Profile, or Cloud Passport reference must resolve to one object in its context. "
        "A missing or ambiguous target fails generation. "
        "A dynamic reference, or a target the check cannot see, stays for review.",
    ),
    "INT-3": RuleMeta(
        "INT-3",
        "No shadowed same-name overrides",
        IssueType.WARNING,
        Action.FIX,
        "A used Credential file, Shared Template Variable, or Resource Profile Override name should be defined at one scope. "
        "The same name at the environment, cluster, and repository layers is shadowed, and one definition wins. "
        "Same-named ParameterSet fragments can merge, so they stay outside this check.",
    ),
    "INT-4": RuleMeta(
        "INT-4",
        "No unreferenced entities",
        IssueType.INFORMATION,
        Action.REVIEW,
        "An authored ParameterSet, Shared Template Variable, Resource Profile Override, or Credential entry with no local reference is unused. "
        "EnvGene ignores an unreferenced entity. "
        "A finding does not prove that removal is safe, because external templates and rendered references are not fully analyzed.",
    ),
    "NAME-1": RuleMeta(
        "NAME-1",
        "Different keys may name the same concept",
        IssueType.INFORMATION,
        Action.REVIEW,
        "Different parameter names with the same non-empty string value may name one concept. "
        "Equal values are a review candidate, not proof that the keys mean the same thing. "
        "Collapse the names only after you confirm that every consumer reads the same concept.",
    ),
    "NAME-2": RuleMeta(
        "NAME-2",
        "Filename stem must equal the name field",
        IssueType.WARNING,
        Action.FIX,
        "The filename stem of a connected ParameterSet or artifact definition must equal its name field. "
        "EnvGene uses the filename as the reference key. "
        "A missing name stays for review.",
    ),
    "NAME-3": RuleMeta(
        "NAME-3",
        "Filenames, directories, and namespaces use kebab-case",
        IssueType.INFORMATION,
        Action.REVIEW,
        "Connected authored filenames, and cluster and environment directory names, use kebab-case. "
        "Generated Namespace directories stay outside this check. "
        "Do not rename a file when generation or another reference still depends on the current spelling.",
    ),
    "NAME-8": RuleMeta(
        "NAME-8",
        "Name the Cloud Passport passport",
        IssueType.WARNING,
        Action.FIX,
        "Name the default Cloud Passport passport, and name its credentials file passport-creds. "
        "That name lets each environment in the cluster associate the passport without an explicit inventory field. "
        "The check runs when the cluster has one ordinary passport.",
    ),
    "NAME-4": RuleMeta(
        "NAME-4",
        "Bound ParameterSet stem is <subject>-<category>",
        IssueType.INFORMATION,
        Action.REVIEW,
        "Name a bound ParameterSet by subject and category, for example postgresql-deploy. "
        "Keep the cluster name, the environment name, a ticket, and a release marker out of the name. "
        "The file location already shows the scope.",
    ),
}


def defaults_for(rule_id: str) -> tuple[IssueType, Action]:
    item = RULES[rule_id]
    return item.default_issue_type, item.default_action
