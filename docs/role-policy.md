# Dreamaker role policy

| Capability | R0001 System admin | R0002 Sales | R0003 Company admin | R0004 Employee / driver |
| --- | --- | --- | --- | --- |
| Users | Manage all four roles | No access | Manage R0004 in own company | No access |
| Companies | Manage all | Manage assigned companies | View own company | No access |
| Cars | Manage all | Manage assigned companies | Manage own company | View own company |
| Inspections | Manage all | Manage assigned companies | Manage own company | Record inspections for own company |
| Tires / stock | Manage all | Read assigned companies | Read own company | Inspection lookup only |
| Repairs / documents | Manage all | Manage assigned companies | Manage own company | No authenticated management access |
| Brands / tire sizes | Manage | No access | No access | No access |

Company scope is resolved centrally in `role_policy.allowed_company_ids`:

- R0001 has unrestricted scope.
- R0002 uses `company.company_user_salse_provider`.
- R0003 uses the user's `user_company_id` plus companies where they are `company_username_id`.
- R0004 uses the user's `user_company_id`.

Menu and route guards are for user experience. Flask API checks remain the security boundary.
