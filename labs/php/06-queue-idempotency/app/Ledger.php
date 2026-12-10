<?php

declare(strict_types=1);

namespace QueueLab;

use PDO;

final class Ledger
{
    public const AMOUNT_CENTS = 100;

    public static function connect(): PDO
    {
        return new PDO('mysql:host=mysql;port=3306;dbname=php06;charset=utf8mb4', 'php06', getenv('LAB_MYSQL_PASSWORD'), [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_EMULATE_PREPARES => false,
        ]);
    }

    public static function connectionId(PDO $db): int
    {
        return (int) $db->query('SELECT CONNECTION_ID()')->fetchColumn();
    }

    public static function claim(PDO $db, string $businessId): void
    {
        $db->prepare('INSERT INTO operation_claims (business_id) VALUES (?)')->execute([$businessId]);
    }

    public static function write(PDO $db, string $businessId): void
    {
        $db->prepare('INSERT INTO ledger (business_id, amount_cents) VALUES (?, ?)')
            ->execute([$businessId, self::AMOUNT_CENTS]);
    }

    public static function snapshot(PDO $db, string $businessId): array
    {
        $ledger = $db->prepare('SELECT id, business_id, amount_cents FROM ledger WHERE business_id = ? ORDER BY id');
        $claims = $db->prepare('SELECT business_id FROM operation_claims WHERE business_id = ?');
        $sum = $db->prepare('SELECT COALESCE(SUM(amount_cents), 0) FROM ledger WHERE business_id = ?');
        foreach ([$ledger, $claims, $sum] as $statement) {
            $statement->execute([$businessId]);
        }

        return [
            'business_id' => $businessId,
            'ledger_rows' => $ledger->fetchAll(PDO::FETCH_ASSOC),
            'claim_rows' => $claims->fetchAll(PDO::FETCH_COLUMN),
            'total_cents' => (int) $sum->fetchColumn(),
        ];
    }

    public static function counts(PDO $db): array
    {
        return $db->query(
            'SELECT (SELECT COUNT(*) FROM ledger) AS ledger_count, (SELECT COUNT(*) FROM operation_claims) AS claim_count'
        )->fetch(PDO::FETCH_ASSOC);
    }
}
