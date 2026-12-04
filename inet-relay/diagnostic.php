<?php
declare(strict_types=1);

/**
 * Narri Store iNET outbound-IP diagnostic.
 *
 * Upload this file temporarily to the iNET hosting document root (or a
 * password-protected test directory). Set NARRI_DIAGNOSTIC_TOKEN in the
 * hosting PHP environment before use. Delete this file after testing.
 *
 * This endpoint makes no TapHoaCloud requests and never handles API secrets.
 */

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');

$expectedToken = getenv('NARRI_DIAGNOSTIC_TOKEN') ?: '';
$providedToken = $_SERVER['HTTP_X_DIAGNOSTIC_TOKEN'] ?? '';

if ($expectedToken === '' || !hash_equals($expectedToken, $providedToken)) {
    http_response_code(403);
    echo json_encode(['ok' => false, 'error' => 'forbidden'], JSON_UNESCAPED_SLASHES);
    exit;
}

if (!function_exists('curl_init')) {
    http_response_code(500);
    echo json_encode(['ok' => false, 'error' => 'php_curl_extension_missing']);
    exit;
}

$ch = curl_init('https://api.ipify.org?format=json');
curl_setopt_array($ch, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 8,
    CURLOPT_TIMEOUT => 15,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
    CURLOPT_HTTPHEADER => ['Accept: application/json'],
]);

$body = curl_exec($ch);
$errno = curl_errno($ch);
$error = curl_error($ch);
$status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
$contentType = (string) curl_getinfo($ch, CURLINFO_CONTENT_TYPE);
curl_close($ch);

if ($body === false || $errno !== 0 || $status !== 200) {
    http_response_code(502);
    echo json_encode([
        'ok' => false,
        'error' => 'outbound_ip_check_failed',
        'curl_errno' => $errno,
        'http_status' => $status,
        'detail' => substr($error, 0, 160),
    ], JSON_UNESCAPED_SLASHES);
    exit;
}

$decoded = json_decode($body, true);
$ip = is_array($decoded) ? ($decoded['ip'] ?? null) : null;

if (!is_string($ip) || filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4) === false) {
    http_response_code(502);
    echo json_encode(['ok' => false, 'error' => 'invalid_ip_response']);
    exit;
}

echo json_encode([
    'ok' => true,
    'outbound_ipv4' => $ip,
    'matches_expected_host_ip' => ($ip === '202.92.6.37'),
    'http_status' => $status,
    'content_type' => $contentType,
    'note' => 'This checks the hosting outbound IP only; it does not test TapHoaCloud authentication or Cloudflare access.',
], JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT);
