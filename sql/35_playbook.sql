-- One-page operations playbook: segment -> objective -> action -> offer guidance -> KPI.
-- This is the business translation layer of the project.

CREATE OR REPLACE TABLE marts.segment_action_playbook AS
SELECT *
FROM (VALUES
    (1, 'Champions', 'Protect and grow',
     'VIP recognition; early access to new categories; personalised replenishment reminders; cross-sell into adjacent departments; avoid blanket discounts.',
     'Value-add and access rather than deep price cuts.',
     'Retention; basket size; category breadth; full-price sales share.'),
    (2, 'Loyal Mainstay', 'Grow value per household',
     'Tiered loyalty rewards; category-expansion bundles; seasonal stock-up reminders; test targeted offers against a holdout.',
     'Moderate, targeted incentives tied to a specific behaviour.',
     'Basket size; trips; 30/60-day repeat rate; incremental margin after offer.'),
    (3, 'High-Value At Risk', 'Win back before lapse',
     'Prioritised outreach; high-value win-back offer; remind of favourite categories; investigate service or assortment reasons for lapse.',
     'Stronger personalised incentive justified by historical value.',
     'Reactivation within 14/30 days; recovered sales; cost per reactivation.'),
    (4, 'Recent Low-Frequency', 'Build a habit',
     'Onboarding sequence; second- and third-trip incentive; category discovery; replenishment reminders for frequently bought items.',
     'Low-cost next-trip incentive with a clear expiry window.',
     'Second purchase rate; 30-day retention; activation cost.'),
    (5, 'Mid-Value Developing', 'Increase frequency and basket',
     'Bundle recommendations; seasonal campaigns; controlled promotion tests; monitor promotion dependence.',
     'Test small incentives against a holdout before scaling.',
     'Incremental trips; basket value; promotion ROI.'),
    (6, 'Hibernating Low-Value', 'Reactivate cheaply or suppress',
     'Low-cost automated win-back; stop costly contacts after repeat non-response; keep on low-frequency reminder list.',
     'Minimal discount depth; cap contact frequency.',
     'Reactivation rate; contact cost per reactivation; share of sales from full price.')
) AS t(priority, segment, objective, recommended_actions, offer_guidance, kpis);
