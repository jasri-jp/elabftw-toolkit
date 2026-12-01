# 7. Permissions (read / write)

Setting read permissions (canread) and write permissions (canwrite) on Experiments and Resource / Database items.

## The short version

```python
perm = elab.experiments.entry(experiment_id).permissions   # for an item: elab.items.entry(item_id).permissions

perm.set_read_base(elab.permission_base.team)          # read: team members
perm.set_write_base(elab.permission_base.owner_admin)  # write: owner and admins
```

## Checking the current permissions

```python
permissions = elab.experiments.entry(experiment_id).permissions

entity = permissions.read()
print(entity.get("canread_base"))
print(entity.get("canread"))
print(entity.get("canwrite_base"))
print(entity.get("canwrite"))

permissions.base_permissions(debug=True)   # available base permissions
```

## Base permissions

Use `elab.permission_base.*` rather than strings for base permissions. The three most common:

| Value | Meaning |
| --- | --- |
| `elab.permission_base.team` | Team members only |
| `elab.permission_base.owner_admin` | Owner and admins only |
| `elab.permission_base.owner_only` | Owner only |

`organization` and `public` grant very broad access, so `permissions.py` rejects them by default. Only if you really need them, set this environment variable explicitly:

```bash
ELABFTW_ALLOW_BROAD_PERMISSIONS=1
```

### Setting base permissions only

```python
elab.experiments.entry(experiment_id).permissions.set_read_base(elab.permission_base.team)
elab.experiments.entry(experiment_id).permissions.set_write_base(elab.permission_base.owner_admin)

# same for Resource / Database items
elab.items.entry(item_id).permissions.set_read_base(elab.permission_base.owner_only)
elab.items.entry(item_id).permissions.set_write_base(elab.permission_base.owner_admin)
```

## Additionally allowing User Groups

The eLabFTW API payload uses the key name `teamgroups`, but to match the UI this library uses the names `usergroup` / `usergroups`.

```python
perm = elab.experiments.entry(experiment_id).permissions
perm.usergroups(debug=True)                     # list User Groups

# read: Owner/Admin + the given User Group
perm.set_read_permissions(base=elab.permission_base.owner_admin, usergroup_names=["example_group"])
# write: Owner/Admin + the given User Group
perm.set_write_permissions(base=elab.permission_base.owner_admin, usergroup_names=["example_group"])

# if you know the internal ID, the name lookup can be skipped
perm.set_read_permissions(base=elab.permission_base.owner_admin, usergroup_ids=[3])
```

## Additionally allowing individual users

Users can be found by full name or email address and given extra permissions.

```python
perm.users(debug=True)                           # list users

perm.set_read_permissions(base=elab.permission_base.owner_admin, user_names=["Example User"])
perm.set_write_permissions(base=elab.permission_base.owner_admin, user_names=["Example User"])

# by User ID if you know it
perm.set_write_permissions(base=elab.permission_base.owner_admin, user_ids=[1])
```

## User Groups and users together

```python
elab.experiments.entry(experiment_id).permissions.set_read_permissions(
    base=elab.permission_base.owner_admin,
    usergroup_names=["test_group"],
    user_names=["Example User"],
)
```

## Other methods

| Call | Description |
| --- | --- |
| `perm.usergroup_id(name)` / `perm.usergroup_ids(names)` | User Group IDs from names |
| `perm.user_id(value)` / `perm.user_ids(names)` | User IDs from names or email addresses |
| `perm.patch(payload)` | PATCH a permissions payload as is |
| `perm.restrict_read_to_usergroups(names)` / `perm.restrict_write_to_usergroups(names)` | Restrict to the given User Groups |

## Pitfalls

- `set_read_permissions()` / `set_write_permissions()` replace `canread` / `canwrite` with exactly the given set. To keep existing User Groups or users, check the current values with `read()` first and include them.
- Changing permissions changes who can read and edit. Verify on test entries before applying to production data.
- `read/write permission lockdown` (`canread_is_immutable` / `canwrite_is_immutable`) is not supported. eLabFTW rejects changing them on existing entries, so this library does not modify them.
- For permissions of Experiments created from templates, see [4. Creating](04_creating_and_templates.md#what-is-filled-in-when-creating-from-a-template).

Next: [8. Lock and timestamp](08_lock_and_timestamp.md).
