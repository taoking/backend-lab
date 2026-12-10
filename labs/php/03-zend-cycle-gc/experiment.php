<?php

declare(strict_types=1);

const INPUT = '/run/zend-cycle-gc/input.json';
const PAIRS = 128;
const PAYLOAD_BYTES = 16 * 1024;

final class Node
{
    public ?self $peer = null;

    public function __construct(public readonly string $payload)
    {
    }
}

/** @param list<WeakReference<Node>> $references */
function sample(string $stage, array $references): void
{
    $alive = 0;
    foreach ($references as $reference) {
        // get() 的临时强引用在比较结束时释放。
        $alive += (int) ($reference->get() !== null);
    }

    $gc = gc_status();
    $used = memory_get_usage(false);
    $real = memory_get_usage(true);
    $smaps = file_get_contents('/proc/self/smaps_rollup');
    if ($smaps === false || !preg_match('/^Rss:[ \t]+([0-9]+) kB$/m', $smaps, $rss)) {
        throw new RuntimeException('无法读取 /proc/self/smaps_rollup 的 Rss');
    }

    printf(
        "stage=%s weak_refs=%d alive=%d roots=%d runs=%d collected=%d threshold=%d php_used_bytes=%d php_real_bytes=%d rss_bytes=%d\n",
        $stage,
        count($references),
        $alive,
        $gc['roots'],
        $gc['runs'],
        $gc['collected'],
        $gc['threshold'],
        $used,
        $real,
        (int) $rss[1] * 1024,
    );
    echo $rss[0], "\n";
}

function run(string $arm): void
{
    if (!is_file(INPUT)) {
        throw new RuntimeException('请先执行 ./run.sh seed');
    }
    $input = json_decode(file_get_contents(INPUT), true, flags: JSON_THROW_ON_ERROR);
    $pairs = $input['pairs'];
    $bytes = $input['payload_bytes'];
    printf("arm=%s pid=%d pairs=%d bytes_per_node=%d\n", $arm, getmypid(), $pairs, $bytes);

    $owners = [];
    $references = [];
    sample('initial', $references);

    $payloadBytes = 0;
    for ($i = 0; $i < $pairs; $i++) {
        // 每次 str_pad 都分配一份新的字符串，编号使载荷内容也互异。
        $left = new Node(str_pad((string) (2 * $i), $bytes, 'x'));
        $right = new Node(str_pad((string) (2 * $i + 1), $bytes, 'x'));
        $left->peer = $right;
        if ($arm === 'cyclic') {
            $right->peer = $left;
        }
        $owners[] = $left;
        $references[] = WeakReference::create($left);
        $references[] = WeakReference::create($right);
        $payloadBytes += strlen($left->payload) + strlen($right->payload);
    }
    unset($left, $right);
    printf("allocated_payload_bytes=%d\n", $payloadBytes);
    sample('allocated', $references);

    unset($owners);
    sample('after_unset', $references);

    printf("gc_collect_cycles_return=%d\n", gc_collect_cycles());
    sample('after_collect', $references);

    printf("gc_mem_caches_return_bytes=%d\n", gc_mem_caches());
    sample('after_mem_caches', $references);
}

switch ($argv[1] ?? '') {
    case 'ready':
        printf(
            "php=%s sapi=%s arch=%s memory_limit=%s zend.enable_gc=%s gc_enabled=%d opcache.enable_cli=%s USE_ZEND_ALLOC=%s seed_present=%s\n",
            PHP_VERSION,
            PHP_SAPI,
            php_uname('m'),
            ini_get('memory_limit'),
            ini_get('zend.enable_gc'),
            gc_enabled(),
            ini_get('opcache.enable_cli'),
            getenv('USE_ZEND_ALLOC'),
            is_file(INPUT) ? 'yes' : 'no',
        );
        sample('ready', []);
        break;
    case 'seed':
        $input = json_encode(['pairs' => PAIRS, 'payload_bytes' => PAYLOAD_BYTES], JSON_THROW_ON_ERROR) . "\n";
        if (file_put_contents(INPUT, $input, LOCK_EX) !== strlen($input)) {
            throw new RuntimeException('写入实验输入失败');
        }
        echo 'seed=', $input;
        break;
    case 'reset':
        if (is_file(INPUT) && !unlink(INPUT)) {
            throw new RuntimeException('移除实验输入失败');
        }
        printf("reset seed_present=%s\n", is_file(INPUT) ? 'yes' : 'no');
        break;
    case 'acyclic':
    case 'cyclic':
        run($argv[1]);
        break;
    default:
        throw new InvalidArgumentException('需要指定实验操作');
}
