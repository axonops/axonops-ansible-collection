from ansible.module_utils.basic import env_fallback

from .axonops import AxonOps


def make_module_args(module_args: dict) -> dict:
    return {**base_module_args(), **module_args}


# Module arguments that hold a secret. They are masked in the diff and in error messages.
SECRET_ARGUMENTS = (
    'auth_token', 'api_token', 'password', 'webhook_url', 'integration_key', 'opsgenie_key',
    's3_secret_access_key', 'ssh_pass', 'azure_key',
)


def base_module_args() -> dict:
    return {
        "base_url": {"type": 'str', "required": False, "fallback": (env_fallback, ['AXONOPS_URL'])},
        "org": {"type": 'str', "required": True, "fallback": (env_fallback, ['AXONOPS_ORG'])},
        "cluster": {"type": 'str', "required": False, "fallback": (env_fallback, ['AXONOPS_CLUSTER'])},
        "auth_token": {"type": 'str', "required": False, "no_log": True,
                       "fallback": (env_fallback, ['AXONOPS_TOKEN'])},
        "username": {"type": 'str', "required": False, "fallback": (env_fallback, ['AXONOPS_USERNAME'])},
        "password": {"type": 'str', "required": False, "no_log": True,
                     "fallback": (env_fallback, ['AXONOPS_PASSWORD'])},
        "cluster_type": {"type": 'str', "required": False, "fallback": (env_fallback, ['AXONOPS_CLUSTER_TYPE']),
                         'default': 'cassandra'},
        "api_token": {"type": 'str', "required": False, "no_log": True,
                      "fallback": (env_fallback, ['AXONOPS_API_TOKEN'])},
        "override_saas": {"type": 'bool', "required": False, "fallback": (env_fallback, ['AXONOPS_OVERRIDE_SAAS']),
                          'default': False},
        "use_saml": {"type": 'bool', "required": False, "fallback": (env_fallback, ['AXONOPS_USE_SAML']),
                     'default': False},
        "validate_certs": {"type": 'bool', "required": False, "fallback": (env_fallback, ['AXONOPS_VALIDATE_CERTS']),
                          'default': True},

    }

def get_axonops_instance(params):
    return AxonOps(
        org_name=params['org'],
        auth_token=params.get('auth_token', ''),
        base_url=params.get('base_url', ''),
        username=params.get('username', ''),
        password=params.get('password', ''),
        cluster_type=params.get('cluster_type', 'cassandra'),
        api_token=params.get('api_token', ''),
        override_saas=params.get('override_saas', False),
        use_saml=params.get('use_saml', False),
        validate_certs=params.get('validate_certs', True),
        secrets=[params[name] for name in SECRET_ARGUMENTS if params.get(name)]
    )


def diff_without_secrets(before: dict, after: dict) -> dict:
    """
    Build the diff of a module result with the secrets masked.
    no_log hides only the values passed to the module, not the ones that AxonOps has stored.
    """
    masked = {'before': dict(before), 'after': dict(after)}
    for key in SECRET_ARGUMENTS:
        if before.get(key):
            masked['before'][key] = '********'
        if after.get(key):
            masked['after'][key] = '********' if before.get(key) == after[key] else '******** (changed)'
    return masked


def dicts_are_different(a: dict, b: dict) -> bool:
    """
    Check if the dictionaries a and b are different
    """
    # check the keys
    if set(a.keys()) != set(b.keys()):
        return True  # If keys are different, dictionaries are different

    # check the content of the keys
    for key_a, value_a in a.items():
        value_b = b.get(key_a)
        if value_a != value_b:
            return True  # If any value is different, dictionaries are different

    return False  # Dictionaries are identical


def find_by_field(dicts, field, value):
    """
    Find items in a list of dicts by searching a particular field for a value.
    - Returns None if no matching items are found.
    - Returns a single item if only one match is found.
    - Returns a list of items if multiple matches are found.
    """
    matches = [d for d in dicts or [] if d.get(field) == value]

    if not matches:
        return None
    elif len(matches) == 1:
        return matches[0]
    else:
        return matches


def string_to_bool(value):
    return value is not None and value.lower() in ('true', 't', '1', 'yes', 'y')


def bool_to_string(value):
    return 'true' if value else 'false'


def string_or_none(value):
    if value is None or value.lower() in ('none', 'null'):
        return None
    return value


def normalize_numbers(d):
    """
    Recursively normalizes numbers and lists in a dictionary:
    - Converts all integers and floats to floats to ensure consistent comparison.
    - Sorts lists for consistent comparison, unless they contain dictionaries.
    """
    if isinstance(d, dict):
        return {k: normalize_numbers(v) for k, v in d.items()}
    elif isinstance(d, list):
        # Only sort the list if it contains non-dictionary elements
        if all(isinstance(i, (int, float, str)) for i in d):
            return sorted(normalize_numbers(i) for i in d)
        else:
            return [normalize_numbers(i) for i in d]  # Do not sort if dictionaries are present
    elif isinstance(d, (int, float)):
        return float(d)  # Convert all numbers to floats
    elif isinstance(d, str):
        return d.strip()  # Handle strings by stripping whitespace
    return d


# Function to get the ID by name
def get_integration_id_by_name(data, target_name):
    definitions = data.get("Definitions", [])

    for definition in definitions:
        params = definition.get("Params", {})
        name = params.get("name")
        if name == target_name:
            return definition.get("ID")

    return None


def get_value_by_name(checked_filters, filter_name):
    """
    search in a Value / Name dictionary
    """
    if checked_filters:
        for checked_filter in checked_filters:
            if checked_filter['Name'] == filter_name:
                return checked_filter['Value']
    return None
