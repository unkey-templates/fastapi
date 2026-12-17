# Problem types

API errors use `application/problem+json` (RFC 9457). `type` is one of the URIs on this page.

## bad-request

The request was understood and rejected. A cursor that cannot be decoded is a bad request.

## unauthorized

The caller is not authenticated, or the email and password do not match.

## forbidden

The caller is authenticated and is not allowed to perform the action.

## not-found

The resource does not exist for the authenticated user.

## method-not-allowed

The path exists and does not accept this HTTP method.

## conflict

The write collides with an existing record, or a collection still has bookmarks.

## validation-error

The body or query failed validation. `errors` lists each field.

## internal-error

The server failed. The response does not include the exception text.

## service-unavailable

The service could not handle the request right now. Retry later.

## error

A status the service does not name above, such as a payload the server refused
to read. The response still carries the same fields as every other problem.
