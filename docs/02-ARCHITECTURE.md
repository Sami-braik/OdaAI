# 02 | Modular monolith and DRF conventions

One deployable Django service. Group by business capability, separate responsibilities within each app. Paths below are relative to the backend source directory.

```text
manage.py
config/
  settings/{base,local,test,production}.py
  urls.py  wsgi.py  asgi.py
apps/
  common/{exceptions,ownership,logging}.py
  catalog/{models,admin,selectors,serializers,views,urls}.py
  catalog/management/commands/seed_catalog.py
  uploads/{models,storage,services,serializers,views,urls}.py
  uploads/management/commands/purge_expired.py
  analyses/{models,selectors,urls,views}.py
  analyses/serializers/{inputs,outputs}.py
  analyses/services/{create,confirm,results}.py
  analyses/domain/{types,geometry,layout,matching,comparisons}.py
integrations/vision/{base,provider,schemas,prompts,fake}.py
tests/{contract,integration,unit}/
```

Add package initializers, app configs, app-local migrations and tests as needed. Create files when behavior exists. Keep Django dependencies in adapters. Separate catalog reads from analysis writes. Catalog and uploads must not import analysis orchestration. Reference cross-app models lazily in migrations or relations. Avoid an app per table.

## Boundary rules

| Layer | Owns | Excludes |
|---|---|---|
| Presentation | APIView, parsers, permission checks, throttles, serializer validation, HTTP status and response schema | Placement, pricing, provider calls |
| Business | Use cases, ownership decisions, state transitions, typed DTOs, domain rules and transaction boundaries | DRF Request/Response and HTTP status |
| Data and adapters | ORM models, reusable scoped selectors, file storage, provider client, persistence functions | UI formatting and product policy |

- Use HTTP-specific get/post methods and named path routes with as_view(). Apply JSONParser or MultiPartParser explicitly. Set permissions and authentication deliberately. DRF APIView does not automatically apply object permissions when manually loading objects. Scope every query by owner.
- Use Serializer for nested commands/results. Use ModelSerializer for simple catalog projections with explicit fields. Map camelCase with source, e.g. lengthCm = serializers.IntegerField(source="length_cm"). Avoid redundant source when names match. Use validated_data only. Explicitly serialize output; .data alone does not validate an arbitrary external payload. Validate provider output separately.
- Raise typed domain errors and map centrally through DRF's exception handler. Preserve useful headers and response status. Use status.HTTP_201_CREATED etc. No broad catch returning 200. Use reverse() and URL namespaces in tests.
- Small named functions first. Constructor or keyword injection for variable dependencies such as a vision provider, clock or storage. Prefer dataclasses for immutable domain inputs. One provider interface allows a fake and real adapter. Do not add wrappers around every ORM call.
- Use short transaction.atomic blocks for related writes. Provider and file I/O stay outside transactions. No hidden orchestration in signals or model save(). Enforce durable invariants in constraints, request validation in serializers and cross-record rules in services.
- Follow PEP 8, snake_case, PascalCase, explicit return types on domain/service functions, timezone-aware timestamps and Decimal money. Use Ruff formatting/lint. Document decisions with testable reasons. Optimize reads with select_related/prefetch_related, scoped queries and pagination.

## Example boundary, illustrative only

```python
class ConfirmAnalysisAPIView(APIView):
    parser_classes = [JSONParser]
    permission_classes = [HasGuestContext]

    def post(self, request, analysis_id):
        payload = ConfirmInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = confirm_analysis(
            owner=request.guest,
            analysis_id=analysis_id,
            command=payload.validated_data,
        )
        return Response(RoomResultSerializer(result).data, status=status.HTTP_200_OK)
```

The middleware/permission, DTO attributes and serializer sources must agree. Keep view tests and service tests separate.
