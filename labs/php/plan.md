# PHP 任务计划

## 任务、验收与下一步

用户确认使用纯 PHP，按 01 → 02 → 03 逐题实施、独立审核、统筹验收。[研究路线](README.md)维护选题与资料，进度由以下事件表派生。

## 实验事件

```lab-events
01-fpm-worker-queue | PROPOSED | owner | php-owner | README.md
02-opcache-release | PROPOSED | owner | php-owner | README.md
03-zend-cycle-gc | PROPOSED | owner | php-owner | README.md
01-fpm-worker-queue | CONFIRMED | owner | php-owner | 01-fpm-worker-queue/design.md
```

## 待协调

- 01 使用 `lab/php-01-fpm-worker-queue` 和本机回环端口 `13700`。主判据是内部状态和请求顺序，独立复跑一次。
- 02、03 沿用已确认的顺序，在上一题签收后冻结各自设计。Octane 与 Laravel Queue 等待另行立项。
