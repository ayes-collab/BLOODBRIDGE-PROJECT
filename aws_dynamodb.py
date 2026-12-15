import boto3, os
# Uses boto3's default credential chain. On EC2, attach an IAM instance role; do not embed keys.
def dynamodb_resource():
    return boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION","ap-south-1"))
