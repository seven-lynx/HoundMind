## What

<!-- One bullet per step the branch carries: `<id>: <title>`. Then one sentence on what a
user sees that they did not see before. Files are named under Docs, not here. -->

## Why

<!-- The segment page's opening prose, and only when every step of that segment is finished.
Half a segment's reason is a claim the branch does not carry. Otherwise one line:
Owed: Why - <what is still open>. -->

## Steps

<!-- The commits the branch carries, in order, each with the id it ended:
- 45-body/01-skeleton: The body is the steps, and the proof under each -->

## Verification

<!-- Each step's Verify: command, its exit, and the counts it printed, copied from the done
event's evidence. Red-first counts belong here too. A check not run - a device, a release-time
proof - says so and says why. -->

## Behavior

<!-- What a user or caller sees differently, stated so a reviewer can try it. Where the show
cannot prove it: Owed: Behavior - <what was not exercised, and how a person would>. -->

## Docs

<!-- The .md paths under origin/<base>..HEAD, or `none`. A doc the change made stale that is not
in this diff: Owed: Docs - <path> - <what it still says>. -->

## Refs

<!-- Issues this closes (`Closes #123`), the lane a project uses (`Lane: fork`), and a stacked
PR's base (`Stacked on #263`). -->

## Motion impact

<!-- One of: none / dry-run only / commands servos. -->

## Authorship

<!-- Everything in this repository is published under a human name. Before opening the PR:
- author and committer of every commit are your own Git identity; no tool/model trailer;
- the title, this description, and any comment say nothing about how the text was produced;
- no token, WiFi credential, or device hostname appears in the diff or description;
- the branch lives on this repository, not a fork. -->

## Ruling

<!-- A question the plan left open, quoted from the last note that asked for one. A body that
carries this line is refused by `gate --merge` until a person answers it. -->
